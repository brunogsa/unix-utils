#!/usr/bin/env python3
# check-auto-solve-judge-coverage.py - check that the
#   address-pr-comments auto-solve judge ruled every candidate
#   review thread once, with evidence behind each `none`.
#
# Usage:
#   check-auto-solve-judge-coverage.py --candidates <file> \
#     --rulings <file>
#   check-auto-solve-judge-coverage.py --help
#
# stdin: none.
#
# stdout: one "<thread_id>: <problem>" line per candidate with
#   no ruling, per ruling kind outside AI!, AI? and none, per
#   `none` with a blank reason, no evidence or evidence that is
#   not a path:line, URL or SHA, and per ruled non-candidate.
#
#   Nothing when every candidate is ruled correctly.
#
# exit: 0 every candidate ruled, 1 at least one line printed,
#   2 an unreadable or misshaped candidates or rulings file
import argparse
import json
import re
import sys
from pathlib import Path
from typing import NoReturn

RULING_KINDS = ("AI!", "AI?", "none")
NONE_RULING = "none"

PATH_LINE = re.compile(r"[\w./-]*[A-Za-z][\w./-]*:\d+(-\d+)?")
URL = re.compile(r"https?://\S+")

# A hex word with no digit ("acabada") or no letter ("1234567")
# reads as a SHA to a loose match, so a SHA needs one of each.
SHA = re.compile(r"(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}")

EVIDENCE_SHAPES = (PATH_LINE, URL, SHA)


def fail(message) -> NoReturn:
    print(f"check-auto-solve-judge-coverage: {message}", file=sys.stderr)
    sys.exit(2)


def load_json(path, description):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        fail(f"cannot read {description} {path}: {error}")
    except json.JSONDecodeError as error:
        fail(f"{description} {path} is not JSON: {error}")


def load_candidate_ids(path):
    candidates = load_json(path, "candidates file")
    is_thread_list = isinstance(candidates, list) and all(
        isinstance(candidate, dict) and isinstance(candidate.get("thread_id"), str)
        for candidate in candidates
    )
    if not is_thread_list:
        fail(f"candidates file {path} must hold a JSON list of objects with a thread_id")
    return [candidate["thread_id"] for candidate in candidates]


def load_rulings(path):
    rulings = load_json(path, "rulings file")
    is_ruling_map = isinstance(rulings, dict) and all(
        isinstance(ruling, dict) for ruling in rulings.values()
    )
    if not is_ruling_map:
        fail(f"rulings file {path} must hold a JSON object of thread_id to ruling object")
    return rulings


def is_openable_evidence(evidence):
    return isinstance(evidence, str) and any(
        shape.fullmatch(evidence) for shape in EVIDENCE_SHAPES
    )


def list_none_problems(thread_id, ruling):
    problems = []
    reason = ruling.get("text")
    if not isinstance(reason, str) or not reason.strip():
        problems.append(f"{thread_id}: none ruling gives no reason")
    evidence_list = ruling.get("evidence")
    if not isinstance(evidence_list, list) or not evidence_list:
        problems.append(f"{thread_id}: none ruling gives no evidence")
        return problems
    problems += [
        f'{thread_id}: evidence "{evidence}" is not a path:line, URL or SHA'
        for evidence in evidence_list
        if not is_openable_evidence(evidence)
    ]
    return problems


def list_ruling_problems(thread_id, ruling):
    kind = ruling.get("ruling")
    if kind not in RULING_KINDS:
        return [f'{thread_id}: ruling "{kind}" is not one of {", ".join(RULING_KINDS)}']
    if kind == NONE_RULING:
        return list_none_problems(thread_id, ruling)
    return []


def list_problems(candidate_ids, rulings):
    problems = []
    for thread_id in candidate_ids:
        if thread_id not in rulings:
            problems.append(f"{thread_id}: no ruling")
            continue
        problems += list_ruling_problems(thread_id, rulings[thread_id])
    known = set(candidate_ids)
    problems += [
        f"{thread_id}: not a candidate thread" for thread_id in rulings if thread_id not in known
    ]
    return problems


def main():
    parser = argparse.ArgumentParser(
        description="Check that the auto-solve judge ruled every candidate review "
        "thread as AI!, AI? or none, each none with a reason and openable evidence.",
    )
    parser.add_argument("--candidates", required=True, type=Path,
                        help="JSON list of candidate threads, each with a thread_id")
    parser.add_argument("--rulings", required=True, type=Path,
                        help="JSON object of thread_id to {ruling, text, evidence}")
    arguments = parser.parse_args()

    problems = list_problems(
        load_candidate_ids(arguments.candidates), load_rulings(arguments.rulings)
    )
    for problem in problems:
        print(problem)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
