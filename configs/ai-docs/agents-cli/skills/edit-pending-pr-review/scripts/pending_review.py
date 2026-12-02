"""Apply a captured edit to the same pending review and verify its body."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys


SNAPSHOT_HELPER = Path(__file__).resolve().parents[3] / "scripts" / "pin-pr-snapshot.py"
snapshot_helpers = runpy.run_path(str(SNAPSHOT_HELPER))
check_snapshot = snapshot_helpers["check_snapshot"]
LOCK_ROOT = Path("/tmp")


def github(*args, payload=None):
    command = [snapshot_helpers["executable"]("gh"), "api", *args]
    if payload is not None:
        command.extend(["--input", "-"])
    result = subprocess.run(command, input=json.dumps(payload) if payload is not None else None,
                            capture_output=True, text=True, check=True, timeout=60)
    return json.loads(result.stdout) if result.stdout.strip() else None


def positive_id(value):
    if type(value) is not int or value <= 0:
        raise ValueError("expected a positive database ID")
    return value


@contextmanager
def draft_lock(snapshot):
    repository, number = snapshot["repository"], snapshot["number"]
    snapshot_helpers["pr_endpoint"](repository, number)
    lock = LOCK_ROOT / f"pr-review-lock-{repository.replace('/', '-')}-{number}.d"
    lock.mkdir(mode=0o700)
    acquired = lock.stat()
    try:
        yield
    finally:
        if lock.exists() and os.path.samestat(acquired, lock.stat()):
            lock.rmdir()


def pending_contents(snapshot, review_url, viewer):
    check_snapshot(snapshot, github)
    review = github(review_url)
    if (review["state"] != "PENDING" or review.get("submitted_at") is not None
            or review["commit_id"] != snapshot["head_sha"] or review["user"]["id"] != viewer):
        raise ValueError("review is no longer the viewer's pending draft at the pinned commit")
    pages = github("--paginate", "--slurp", review_url + "/comments?per_page=100")
    comments = {}
    for page in pages:
        for comment in page:
            if comment["user"]["id"] == viewer and comment["pull_request_review_id"] == review["id"]:
                comments[comment["id"]] = comment
    return review, comments


def apply_request(snapshot, request):
    operation = request["operation"]
    if operation not in {"read", "revise", "remove"}:
        raise ValueError("expected read, revise or remove")
    repository = snapshot["repository"]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        raise ValueError("invalid repository name")
    review_url = (f"repos/{repository}/pulls/{positive_id(snapshot['number'])}"
                  f"/reviews/{positive_id(request['review_id'])}")
    viewer = github("user")["id"]
    review, comments = pending_contents(snapshot, review_url, viewer)
    if operation == "read":
        return {"review": review, "comments": list(comments.values())}
    comment_id = request.get("comment_id")
    if comment_id is None and operation == "remove":
        raise ValueError("removing a summary finding requires revising the review body")
    target = review if comment_id is None else comments.get(positive_id(comment_id))
    desired = request["expected_body"] if operation == "revise" else None
    if operation == "revise" and not isinstance(desired, str):
        raise ValueError("revision requires a replacement body")
    if not isinstance(request["marked_body"], str):
        raise ValueError("edit requires the captured draft body")
    receipt = {"review_id": review["id"], "comment_id": comment_id, "body": desired}
    if (target is None and operation == "remove") or (target and target["body"] == desired):
        return receipt
    if target is None or target["body"] != request["marked_body"]:
        raise ValueError("draft changed since capture")
    endpoint = f"repos/{repository}/pulls/comments/{comment_id}"
    if operation == "remove":
        github("--method", "DELETE", endpoint)
    elif comment_id is None:
        github("--method", "PUT", review_url, payload={"body": desired})
    else:
        github("--method", "PATCH", endpoint, payload={"body": desired})
    review, comments = pending_contents(snapshot, review_url, viewer)
    saved = review if comment_id is None else comments.get(comment_id)
    if (desired is None and saved is not None) or (desired is not None and
                                                    (saved is None or saved["body"] != desired)):
        raise ValueError("pending review readback differs from the intended edit")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("request", type=Path)
    args = parser.parse_args()
    try:
        snapshot = json.loads(args.snapshot.read_text())
        request = json.loads(args.request.read_text())
        with draft_lock(snapshot):
            receipt = apply_request(snapshot, request)
    except FileExistsError as error:
        print(f"review lock held: {error.filename}; retry after the holder exits "
              "or retire the abandoned lock after 30 minutes", file=sys.stderr)
        return 1
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
