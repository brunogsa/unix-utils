#!/usr/bin/env python3
# backfill-landed-at.py - Date old "change landed" learnings.
#
# Usage:
#   backfill-landed-at.py [--learning-folder <dir>]
#   backfill-landed-at.py --help
#
# stdin: nothing
# stdout: JSON {dated, undated: [{name, cause}], complete}
# stderr: one "name: cause" line per undated learning
# exit: 0 when complete, 1 when a PR or a write failed

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SKILL_SCRIPTS))

import learning_recovery  # noqa: E402
import learning_dedupe  # noqa: E402
import learning_sources  # noqa: E402
import learning_store  # noqa: E402
import learning_window  # noqa: E402

github_reader = learning_recovery.github_reader
APPEND_SCRIPT = (SKILL_SCRIPTS.parents[2] / "scripts"
                 / "append-learning-record.py")

# What the readers need to list a record as a learning again,
# so the dated record replaces the undated one.
READABLE_FIELDS = ("raised_by", "severity", "severity_source",
                   "outcome")
NO_PR_CAUSE = "has no PR to take a merge time from"


def undated_learnings(folder):
    """The latest learning of each finding that reads "change
    landed" and carries no landing date."""
    learnings, _ = learning_sources.list_learnings(folder)
    merged = learning_dedupe.merge_learnings(learnings)["queued"]
    return learning_window.landed_without_date(merged)


def name_of(learning):
    """The finding id, else the proof key's thread id."""
    return learning.get("finding_id") or learning["proof_key"][0]


def learnings_by_pr(learnings):
    """{PR reference or None: its learnings}, in the order each
    first appears."""
    groups: dict = {}
    for each in learnings:
        groups.setdefault(each.get("pr") or None, []).append(each)
    return groups


def dated_record(learning, *, url, landed_at, now):
    """The landing record of the recovery read, plus the fields
    that keep it listed as the finding's latest learning."""
    record = learning_recovery.landing_record(
        learning, url=url, landed_at=landed_at, now=now)
    record.update({field: learning[field] for field in READABLE_FIELDS
                   if learning.get(field) is not None})
    if "raised_by" not in record and learning.get("note"):
        record["developer_note"] = learning["note"]
    return record


def append_record(folder, record):
    """None once append-learning-record.py stored the record,
    else its stderr."""
    result = subprocess.run(
        [sys.executable, str(APPEND_SCRIPT), "--learning-folder",
         str(folder)],
        input=json.dumps(record), capture_output=True, text=True)
    if result.returncode == 0:
        return None
    return result.stderr.strip() or f"exit {result.returncode}"


def pr_merge_time(url, learnings, *, runner, resolve_repo, sleep):
    """(merge time as UTC text, None), or (None, the cause it
    cannot be had)."""
    try:
        state, landed_at = learning_recovery.read_pr_state(
            url, learnings, runner=runner, resolve_repo=resolve_repo,
            sleep=sleep)
    except github_reader.SourceUnreadable as error:
        return None, f"PR {url} unreadable: {error}"
    if landed_at is None:
        return None, f"PR {url} has no merge time (it is {state})"
    return landed_at, None


def backfill_landed_at(folder, *, runner=github_reader.gh_runner,
                       resolve_repo=github_reader.repo_of_cwd,
                       sleep=time.sleep, now=None):
    """{"dated": the records written, "undated": a {"name",
    "cause"} per learning left without a date, "complete": False
    when a learning with a PR is left undated}. A learning with
    no PR stays undated and does not fail completeness."""
    now = now or datetime.now(timezone.utc)
    dated: list[dict] = []
    undated: list[dict] = []
    is_complete = True
    for url, learnings in learnings_by_pr(
            undated_learnings(folder)).items():
        if url is None:
            undated.extend({"name": name_of(each), "cause": NO_PR_CAUSE}
                           for each in learnings)
            continue
        landed_at, cause = pr_merge_time(
            url, learnings, runner=runner, resolve_repo=resolve_repo,
            sleep=sleep)
        for each in learnings:
            record = dated_record(
                each, url=url, landed_at=landed_at, now=now)
            failure = cause or append_record(folder, record)
            if failure:
                undated.append({"name": name_of(each), "cause": failure})
                is_complete = False
            else:
                dated.append(record)
    return {"dated": dated, "undated": undated, "complete": is_complete}


def main(argv=None, **backfill_kwargs):
    parser = argparse.ArgumentParser(
        description="Date each 'change landed' learning that has no "
                    "landing date from its PR's merge time.")
    parser.add_argument(
        "--learning-folder", type=Path,
        default=learning_store.DEFAULT_STORE_FOLDER,
        help="the queue folder holding the day files")
    arguments = parser.parse_args(argv)
    result = backfill_landed_at(
        arguments.learning_folder, **backfill_kwargs)
    print(json.dumps(result))
    for each in result["undated"]:
        print(f"{each['name']}: {each['cause']}", file=sys.stderr)
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
