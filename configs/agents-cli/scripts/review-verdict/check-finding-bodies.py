#!/usr/bin/env python3
# check-finding-bodies.py - Check that every finding body in
# a verdict file or a findings JSON array follows the review
# comment layout and its length budget.
#
# Findings with the [test-sdd] tag use their own layout and
# are checked only for Markdown formatting.
#
# The parsing and the per-body checks live in the sibling
# finding_bodies package; this file is the CLI.
#
# A code finding's body carries an **Anchor** line pinning it
# to the reviewed commit, and an APPLIED one a **Fix anchor**
# line; both become required after 2026-12-25 (--today pins
# the day). Planned-test and --format-only findings need none.
#
# Usage:
#   check-finding-bodies.py [--format-only] \
#       [--today YYYY-MM-DD] <verdict.md> [<verdict.md> ...]
#   check-finding-bodies.py --findings-json <findings.json>
#
# stdout: "<path>: <finding N|line L>: <reason>" per verdict
#         violation; "<json path>: finding I (<path>:<line>):
#         <reason>" per JSON violation, I counted from 1.
#
# stderr: a usage message, or why a file could not be used.
#
# exit: 0 when every finding passes, 1 on any violation,
#       2 on a usage error, an unreadable file, invalid JSON,
#       a non-array, or an element without a body or path

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import NoReturn

sys.path.insert(0, str(Path(__file__).resolve().parent))

from finding_bodies.checks import check_finding, check_finding_format, check_json_body
from finding_bodies.parsing import parse_findings

MISPLACED_HEADING_REASON = "numbered finding heading must be '### N.'"

# Heading lens tag of a test-sdd finding, which follows
# test-sdd's own schema, so the review comment layout is
# not applied to it.
TEST_SDD_LENS_TAG = "test-sdd"

JSON_STRING_FIELDS = ("body", "path")


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="check-finding-bodies.py",
        description="Check verdict finding bodies against the review comment layout.",
    )
    parser.add_argument("paths", nargs="*", metavar="verdict.md")
    parser.add_argument(
        "--format-only", action="store_true",
        help="check Markdown and JSON formatting in verdict findings with their own layout",
    )
    parser.add_argument(
        "--findings-json", metavar="findings.json",
        help="check the 'body' of each element of a JSON array of findings",
    )
    parser.add_argument(
        "--today", metavar="YYYY-MM-DD", type=_iso_day,
        help="the day that decides which dated legacy forms are still read (default: today)",
    )
    return parser


def _iso_day(text):
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"must be a YYYY-MM-DD day; got {text!r}") from error


def _exit_unusable(path, why) -> NoReturn:
    print(f"check-finding-bodies.py: cannot use {path}: {why}", file=sys.stderr)
    sys.exit(2)


def _read_all(paths):
    texts = {}
    for path in paths:
        try:
            with open(path, encoding="utf-8") as handle:
                texts[path] = handle.read()
        except (OSError, UnicodeDecodeError) as error:
            print(f"check-finding-bodies.py: cannot read {path}: {error}", file=sys.stderr)
            sys.exit(2)
    return texts


def _require_string_fields(json_path, index, finding):
    for field in JSON_STRING_FIELDS:
        is_present = isinstance(finding, dict) and isinstance(finding.get(field), str)
        if not is_present:
            _exit_unusable(json_path, f"finding {index} has no string '{field}' field")


def _load_json_findings(json_path):
    """Return the findings array, exiting 2 when the file cannot
    be read or any element lacks a string body or path."""
    text = _read_all([json_path])[json_path]
    try:
        findings = json.loads(text)
    except json.JSONDecodeError as error:
        _exit_unusable(json_path, f"invalid JSON: {error}")
    if not isinstance(findings, list):
        _exit_unusable(json_path, "must hold a JSON array of findings")
    for index, finding in enumerate(findings, start=1):
        _require_string_fields(json_path, index, finding)
    return findings


def _verdict_report_lines(path, text, *, format_only, today):
    """Return one output line per violation of one verdict."""
    findings, misplaced_heading_lines = parse_findings(text, today=today)
    lines = [
        f"{path}: line {line_number}: {MISPLACED_HEADING_REASON}"
        for line_number in misplaced_heading_lines
        if not format_only
    ]
    for finding in findings:
        own_layout = format_only or TEST_SDD_LENS_TAG in finding.heading_tokens
        check = check_finding_format if own_layout else check_finding
        lines += [
            f"{path}: finding {finding.number}: {reason}"
            for reason in check(finding)
        ]
    return lines


def _report_verdicts(paths, *, format_only, today):
    report_lines = []
    for path, text in _read_all(paths).items():
        report_lines += _verdict_report_lines(path, text, format_only=format_only, today=today)
    for line in report_lines:
        print(line)
    return bool(report_lines)


def _report_json_findings(json_path):
    has_violation = False
    for index, finding in enumerate(_load_json_findings(json_path), start=1):
        location = f"{finding['path']}:{finding.get('line')}"
        for reason in check_json_body(finding["body"], finding["path"]):
            print(f"{json_path}: finding {index} ({location}): {reason}")
            has_violation = True
    return has_violation


def main():
    parser = _build_parser()
    args = parser.parse_args()
    has_one_mode = bool(args.paths) != bool(args.findings_json)
    if not has_one_mode:
        parser.error("pass verdict.md paths or --findings-json, exactly one of the two")
    if args.findings_json:
        if args.format_only:
            parser.error("--format-only requires verdict.md paths")
        has_violation = _report_json_findings(args.findings_json)
    else:
        has_violation = _report_verdicts(
            args.paths, format_only=args.format_only, today=args.today,
        )
    sys.exit(1 if has_violation else 0)


if __name__ == "__main__":
    main()
