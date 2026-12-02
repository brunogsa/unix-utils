#!/usr/bin/env python3
# get-confirmed-findings.py - Keep the confirmed findings of
# the review legs, cap the Nits and write the Dropped section.
#
# Usage:
#   get-confirmed-findings.py <legs.json> [--verdict <file>]
#
# stdin: none.
#
# stdout: JSON {"findings": [...], "dropped": [...]}, findings
#   in emit order.
#
#   Each dropped entry holds title, path, line, stage,
#   line_hash (12 hex of the cited line) and its line text.
#
# stderr: why the input could not be used.
#
# exit: 0 on success, 2 on a bad flag or unreadable input.
#
# legs.json: {"legs": [[finding, ...], ...], "skipped": [...],
#   "off_diff": [...]}.
#
# finding: {"title", "severity", "confidence",
#   "sites": [{"path", "line", "content"}]}, plus
#   "verdict": "drop" when the confirmation drops it at any
#   confidence and "pre_existing": true for a finding tagged
#   [Pre-Existing].
#
# A drop by the confirmation names the confidence it rated.
#
# A finding with an "item" field (e.g. "#30", the TaskList item
# it came from) gets " - **Item**: <item>" at the end of its
# Dropped line. Deleting the item is the caller's job.
#
# A --verdict file that does not exist counts as no prior
# verdict: every finding is new and the file is created.
#
# Findings from different legs with the same title and first
# site merge into one, at the higher confidence. Findings of
# one leg never merge, so two distinct Nits of one leg that
# share title and first site stay two findings.
#
# With --verdict, a "## Dropped" section holding every Dropped
# line, every skipped line and one count line for the off_diff
# items (never one line per item) goes after the last finding.
#
# A Nit the verdict file's Dropped section already lists as
# dropped by the nit cap, with the same title, path and line
# hash, stays dropped and takes no slot.

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

MIN_CONFIDENCE = 0.8
NIT_CAP = 4
NIT_SEVERITY = "Nit"
VERDICT_DROP = "drop"
STAGE_CONFIRMATION = "confirmation"
STAGE_NIT_CAP = "nit cap"
DROPPED_HEADING = "## Dropped"
LINE_HASH_LENGTH = 12
DROPPED_LINE_PATTERN = re.compile(
    r"^- (?P<title>.+) - (?P<path>\S+):(?P<line>\d+)"
    r" - dropped by the (?P<stage>.+) - line"
    rf" (?P<line_hash>[0-9a-f]{{{LINE_HASH_LENGTH}}})"
    r"( - \*\*Item\*\*: #\d+)?$"
)
EXIT_BAD_INPUT = 2


def hash_cited_line(content):
    return hashlib.sha256(content.encode()).hexdigest()[:LINE_HASH_LENGTH]


def build_dropped_entry(*, finding, stage):
    site = finding["sites"][0]
    line_hash = hash_cited_line(site["content"])
    stage_label = stage
    if stage == STAGE_CONFIRMATION:
        stage_label = f"{stage} at {finding['confidence']}"
    text = (
        f"- {finding['title']} - {site['path']}:{site['line']}"
        f" - dropped by the {stage_label} - line {line_hash}"
    )
    if finding.get("item"):
        text += f" - **Item**: {finding['item']}"
    return {
        "title": finding["title"],
        "path": site["path"],
        "line": site["line"],
        "stage": stage,
        "line_hash": line_hash,
        "text": text,
    }


def split_by_confirmation(findings):
    kept, dropped = [], []
    for finding in findings:
        if (
            finding.get("verdict") == VERDICT_DROP
            or finding["confidence"] < MIN_CONFIDENCE
        ):
            dropped.append(
                build_dropped_entry(finding=finding, stage=STAGE_CONFIRMATION)
            )
        else:
            kept.append(finding)
    return kept, dropped


def rank_key(finding):
    first_site = finding["sites"][0]
    is_pre_existing = finding.get("pre_existing") is True
    return (
        is_pre_existing,
        -finding["confidence"],
        -len(finding["sites"]),
        first_site["path"],
        first_site["line"],
        finding["title"],
    )


def cap_nits(kept):
    nits = [f for f in kept if f["severity"] == NIT_SEVERITY]
    ranked = sorted(nits, key=rank_key)
    over_cap = ranked[NIT_CAP:]
    over_cap_ids = {id(finding) for finding in over_cap}
    remaining = [f for f in kept if id(f) not in over_cap_ids]
    dropped = [
        build_dropped_entry(finding=finding, stage=STAGE_NIT_CAP)
        for finding in over_cap
    ]
    return remaining, dropped


def read_earlier_nit_cap_drops(verdict_path):
    drops = set()
    if not Path(verdict_path).exists():
        return frozenset()
    for line in Path(verdict_path).read_text().splitlines():
        match = DROPPED_LINE_PATTERN.match(line)
        if match and match["stage"] == STAGE_NIT_CAP:
            drops.add((match["title"], match["path"], match["line_hash"]))
    return frozenset(drops)


def is_earlier_nit_cap_drop(finding, earlier_drops):
    site = finding["sites"][0]
    key = (finding["title"], site["path"], hash_cited_line(site["content"]))
    return finding["severity"] == NIT_SEVERITY and key in earlier_drops


def merge_same_finding_across_legs(legs):
    merged = []
    slot_by_identity = {}
    legs_in_slot = {}
    for leg_index, leg in enumerate(legs):
        for finding in leg:
            site = finding["sites"][0]
            identity = (finding["title"], site["path"], site["line"])
            slot = slot_by_identity.get(identity)
            if slot is None:
                slot_by_identity[identity] = len(merged)
                legs_in_slot[identity] = {leg_index}
                merged.append((leg_index, finding))
                continue

            # One leg's findings never merge with each other.
            if leg_index in legs_in_slot[identity]:
                merged.append((leg_index, finding))
                continue
            legs_in_slot[identity].add(leg_index)
            first_leg_index, earlier = merged[slot]
            if finding["confidence"] > earlier["confidence"]:
                merged[slot] = (first_leg_index, finding)
    return [finding for _, finding in merged]


def select_findings(legs, earlier_drops=frozenset()):
    raised_legs = [
        [
            finding
            for finding in leg
            if not is_earlier_nit_cap_drop(finding, earlier_drops)
        ]
        for leg in legs
    ]
    merged = merge_same_finding_across_legs(raised_legs)
    kept, confirmation_drops = split_by_confirmation(merged)
    remaining, cap_drops = cap_nits(kept)
    return remaining, confirmation_drops + cap_drops


def append_dropped_section(*, verdict_path, lines):
    path = Path(verdict_path)
    text = path.read_text() if path.exists() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    section = "\n\n".join([DROPPED_HEADING, *lines])
    Path(verdict_path).write_text(f"{text}\n{section}\n")


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Keep confirmed findings, cap Nits, list Dropped."
    )
    parser.add_argument("legs_json")
    parser.add_argument("--verdict")
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    try:
        data = json.loads(Path(args.legs_json).read_text())
    except (OSError, ValueError) as error:
        print(f"{args.legs_json}: {error}", file=sys.stderr)
        return EXIT_BAD_INPUT
    earlier_drops = (
        read_earlier_nit_cap_drops(args.verdict) if args.verdict else frozenset()
    )
    findings, dropped = select_findings(data["legs"], earlier_drops)
    if args.verdict:
        lines = [entry["text"] for entry in dropped]
        lines += [f"- {line}" for line in data.get("skipped", [])]
        off_diff_count = len(data.get("off_diff", []))
        lines.append(f"- {off_diff_count} off-diff issues not raised")
        append_dropped_section(verdict_path=args.verdict, lines=lines)
    print(json.dumps({"findings": findings, "dropped": dropped}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
