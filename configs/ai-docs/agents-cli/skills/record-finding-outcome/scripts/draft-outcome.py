"""Capture and complete pending draft feedback in the local
learning queue."""

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import learning_store

DRAFT_INTENT_FIELDS = (
    "requested_operation", "expected_body", "marked_body", "target_comment_id",
    "target_requested_operation", "target_expected_body", "target_marked_body",
    "source_first", "resolution", "answer", "evidence",
)


def nonblank(record, field):
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} requires text")
    return value


def capture(folder, record):
    pr = nonblank(record, "pr")
    fields = ("reviewed_commit", "original_finding", "feedback_text")
    saved: dict[str, str | int | None] = {
        "pr": pr,
        **{field: nonblank(record, field) for field in fields},
    }
    if not re.fullmatch(r"https://[^/]+/[^/]+/[^/]+/pull/[1-9][0-9]*", pr):
        raise ValueError("pr requires a canonical pull request URL")
    for field in ("review_id", "comment_id", "occurrence"):
        value = record.get(field, 1 if field == "occurrence" else None)
        if field == "comment_id" and value is None:
            saved[field] = None
            continue
        if type(value) is not int or value < 1:
            raise ValueError(f"{field} requires a positive integer")
        saved[field] = value
    finding_key = [saved[k] for k in ("pr", "review_id", "comment_id", "original_finding",
                                      "feedback_text", "occurrence")]
    intent = {field: record[field] for field in DRAFT_INTENT_FIELDS if field in record}
    retry_key = [finding_key, saved["reviewed_commit"], intent]
    return save_capture(folder=folder, finding_key=finding_key, retry_key=retry_key,
                        record={**saved, **intent})


def save_capture(*, folder, finding_key, retry_key, record):
    receipts = folder / "draft-feedback"
    digest = hashlib.sha256(json.dumps(finding_key).encode()).hexdigest()
    path = receipts / (digest + ".json")
    if path.exists():
        existing = json.loads(path.read_text())
        if existing.get("outcome") != "held" or record.get("resolution") == "held":
            return existing
        retry_digest = hashlib.sha256(json.dumps(retry_key, sort_keys=True).encode()).hexdigest()
        path = receipts / (retry_digest + ".json")
        if path.exists():
            return json.loads(path.read_text())
    record.update(finding_id="draft:" + path.stem, captured_at=utc_now(), state="captured")
    learning_store.replace_whole_file(path, json.dumps(record))
    return record


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def completed_queue_entry(day, *, identity):
    if not day.exists():
        return None
    with day.open() as entries:
        for line in entries:
            existing = json.loads(line)
            if existing.get("finding_id") == identity and existing.get("state") == "complete":
                return existing
    return None


def complete(folder, record):
    identity = nonblank(record, "finding_id")
    if not re.fullmatch(r"draft:[a-f0-9]{64}", identity):
        raise ValueError("invalid draft finding id")
    path = folder / "draft-feedback" / (identity[6:] + ".json")
    saved = json.loads(path.read_text())
    if saved["state"] == "complete":
        return saved
    resolution = nonblank(record, "resolution")
    captured_at = datetime.fromisoformat(saved["captured_at"].replace("Z", "+00:00"))
    day = folder / f"{captured_at:%Y-%m-%d}.jsonl"

    # A killed process may have appended to the capture day
    # before closing the receipt.
    existing = completed_queue_entry(day, identity=identity)
    if existing is not None:
        learning_store.replace_whole_file(path, json.dumps(existing))
        return existing
    saved.update(state="complete", outcome=resolution, resolution=resolution,
                 raised_by="developer", developer_note=saved["feedback_text"],
                 written_by="address-ai-comments", completed_at=utc_now())
    saved.update({k: record[k] for k in ("answer", "evidence") if k in record})
    learning_store.append_record(folder, saved, now=captured_at)
    learning_store.replace_whole_file(path, json.dumps(saved))
    return saved


def pending_receipts(folder, *, pr):
    if not pr:
        raise ValueError("pending requires a PR URL")
    paths = sorted((folder / "draft-feedback").glob("*.json"))
    receipts = (json.loads(path.read_text()) for path in paths)
    return [receipt for receipt in receipts if receipt["pr"] == pr and receipt["state"] == "captured"]


def run_action(action, *, folder, pr):
    if action == "pending":
        return pending_receipts(folder, pr=pr)
    operation = capture if action == "capture" else complete
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return operation(folder, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["capture", "complete", "pending"])
    parser.add_argument("pr", nargs="?")
    parser.add_argument("--learning-folder", type=Path, default=learning_store.DEFAULT_STORE_FOLDER)
    args = parser.parse_args()
    folder = args.learning_folder
    try:
        folder.mkdir(exist_ok=True, parents=True)
        with learning_store.locked(folder):
            result = run_action(args.action, folder=folder, pr=args.pr)
        print(json.dumps(result))
    except (ValueError, OSError, learning_store.StoreError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
