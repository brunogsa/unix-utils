#!/usr/bin/env python3
"""Print task outcomes after the caller verifies the merged verdict."""

import argparse
import importlib.util
import re
import sys
from pathlib import Path

SCOUT_HEADING = re.compile(r"^## #(\d+) \[Scout\].*$", re.MULTILINE)
CLASSIFICATION = re.compile(r"#(\d+) - (in-goal, already fixed|in-goal|off-goal) - (.+)")
SCOUT_MARKER = re.compile(r"\*\*Scout task\*\*: #(\d+)")
FIX_LOCATION = re.compile(r"\S+:\d+\b")


def indexed_sections(markdown):
    headings = list(SCOUT_HEADING.finditer(markdown))
    sections = {}
    for index, heading in enumerate(headings):
        scout_id = heading[1]
        if scout_id in sections:
            raise ValueError(f"duplicate Scout section #{scout_id}")
        end = headings[index + 1].start() if index + 1 < len(headings) else len(markdown)
        sections[scout_id] = markdown[heading.start():end].rstrip()
    return sections


def indexed_classification(markdown):
    classifications = {}
    for line in markdown.splitlines():
        match = CLASSIFICATION.fullmatch(line)
        if not match or match[1] in classifications:
            raise ValueError(f"invalid or duplicate Scout classification: {line}")
        classifications[match[1]] = (match[2], match[3])
    return classifications


def retained_scout_ids(verdict):
    parser_path = Path(__file__).with_name("get-fix-apply-list.py")
    spec = importlib.util.spec_from_file_location("get_fix_apply_list", parser_path)
    parser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    dropped = parser.list_dropped_titles(verdict)
    return {
        match[1]
        for entry in parser.list_in_scope_entries(verdict)
        if entry["title"] not in dropped
        for line in entry["lines"]
        if (match := SCOUT_MARKER.fullmatch(line))
    }


def scout_outcome(scout_id, same_task, classifications, retained):
    kind, reason = classifications.get(scout_id, ("", "classification missing"))
    if kind == "off-goal":
        return "off-goal", reason
    if not same_task:
        return "kept", "live pending task differs from the snapshot"
    if kind == "in-goal, already fixed":
        if FIX_LOCATION.search(reason):
            return "completed", reason
        return "kept", "already-fixed classification lacks path:line evidence"
    if kind == "in-goal":
        if scout_id in retained:
            return "deleted", "retained finding carries the Scout task ID"
        return "kept", "no retained finding carries the Scout task ID"
    return "kept", reason


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("snapshot", "live_snapshot", "classification", "verified_verdict"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        original = indexed_sections(args.snapshot.read_text(encoding="utf-8"))
        current = indexed_sections(args.live_snapshot.read_text(encoding="utf-8"))
        classifications = indexed_classification(args.classification.read_text(encoding="utf-8"))
        retained = retained_scout_ids(args.verified_verdict.read_text(encoding="utf-8"))
        if set(classifications) - original.keys():
            raise ValueError("classification includes Scouts absent from the snapshot")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")

    for scout_id, section in original.items():
        same_task = current.get(scout_id) == section
        outcome, reason = scout_outcome(scout_id, same_task, classifications, retained)
        print(f"#{scout_id} - {outcome} - {reason}")


if __name__ == "__main__":
    sys.exit(main())
