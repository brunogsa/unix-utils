#!/usr/bin/env python3
# get-fix-apply-list.py - list the verdict entries the fix step
#   applies, or validate the judge's rulings on them.
#
# Usage:
#   get-fix-apply-list.py [mode] <verdict-path>
#
# Modes: --candidates, --check, or --sites. The --check mode
# accepts --candidates-file <path>.
#
# verdict-path: a merged verdict_quality-gate_*.md.
#
# stdin: none.
#
# stdout: default - the number of each in-scope entry the judge
#   did not skip or rule INVALID, one per line in file order,
#   empty when none.
#
#   --candidates - the same numbers for judge dispatch.
#   Requires a Findings section and emits no partial list.
#
#   --check - one "<N>: <reason>" line per entry whose ruling
#   is malformed, nothing when every ruling is valid.
#   With --candidates-file, each saved number from --candidates
#   must occur once and carry one explicit ruling.
#
#   --sites - one "<N><TAB><site>" line per line of the
#   **Sites file** of each entry the default mode lists.
#
# An entry whose **Sites file** path names a missing file
#   is left out of the default and --sites output, and
#   "sites file missing: <path>" goes to stderr.
#
# exit: 0 success, 1 unreadable verdict file, missing sites
#   file, Findings missing with --candidates, or bad ruling
#   with --check
import argparse
import importlib.util
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from finding_tags import NEVER_APPLIED_TAGS, VERDICT_SELECTION_MARK

SCRIPTS_DIR = Path(__file__).parent
REVIEW_VERDICT_SCRIPTS = SCRIPTS_DIR / "review-verdict"

PARSE_FENCES_PATH = SCRIPTS_DIR / "parse-fences.py"

ENTRY_START = re.compile(r"^### (?P<number>\d+)\. (?P<heading>.*)$")
BRACKET_TAG = re.compile(r"\[([^\]]*)\]")

FINDINGS_SECTION = re.compile(r"^## Findings\s*$")
DROPPED_SECTION = re.compile(r"^## Dropped\b")
DROPPED_BULLET = re.compile(r"^- (?P<title>.+?) - \S+:\d+ - dropped by the ")

HEADING_TITLE = re.compile(
    rf"^(?:{VERDICT_SELECTION_MARK})?\S+\s+(?:\[[^\]]*\])+\s*(?P<title>.+?)\s*$"
)

JUDGED_FINDING_TAGS = {"metrics", "refactor", "auto-review", "scout"}
EXCLUDED_TAGS = NEVER_APPLIED_TAGS | {"Done"}

# Verdicts written before QUESTION left the severities still sit
# in users' CWDs. Their `[QUESTION]` heading stays excluded
# through this day, ISO-8601 2026-12-25. Delete the exclusion
# once it passes.
LEGACY_QUESTION_TAG = "QUESTION"
LEGACY_QUESTION_LAST_DAY = date(2026, 12, 25)

SITES_FILE_LINE = re.compile(r"^\*\*Sites file\*\*: (?P<path>\S.*)$")
SKIPPED_ANNOTATION = re.compile(r"^SKIPPED \(")
INVALID_ANNOTATION = re.compile(r"^INVALID \(")
INVALID_RULING = re.compile(r"INVALID \((?P<reason>.*)\)")
SKIPPED_RULING_LINE = "SKIPPED (judge ruled Skip)"
RULING_PREFIX = "**Standards check**"
FIX_RULING = re.compile(r"\*\*Standards check\*\*: Fix(?: - \S.*)?")
SKIP_RULING = re.compile(
    r'^\*\*Standards check\*\*: Skip - "(?P<rule>.+)"; '
    r"considered fix: (?P<fix>\S.*)$"
)


def load_toggle_fence():
    spec = importlib.util.spec_from_file_location("parse_fences", PARSE_FENCES_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {PARSE_FENCES_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.toggle_fence


def load_finding_body_checks():
    sys.path.insert(0, str(REVIEW_VERDICT_SCRIPTS))
    return importlib.import_module("finding_bodies.checks")


def read_verdict(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(
            f"get-fix-apply-list.py: cannot read {path}: {error}",
            file=sys.stderr,
        )
        sys.exit(1)


def iter_lines_outside_fences(verdict_text):
    toggle_fence = load_toggle_fence()
    fence_state = (False, "", 0)
    for line in verdict_text.splitlines():
        previous_state = fence_state
        fence_state = toggle_fence(line, *fence_state)
        is_inside_fence = previous_state[0] or fence_state[0]
        if not is_inside_fence:
            yield line


def is_in_scope(tags, is_findings_section, today):
    if tags & EXCLUDED_TAGS:
        return False
    is_legacy_question = (
        LEGACY_QUESTION_TAG in tags and today <= LEGACY_QUESTION_LAST_DAY
    )
    if is_legacy_question:
        return False
    return is_findings_section and bool(tags & JUDGED_FINDING_TAGS)


def new_entry(entry_start):
    title = HEADING_TITLE.match(entry_start["heading"])
    return {
        "number": entry_start["number"],
        "title": title["title"] if title else "",
        "lines": [],
    }


def list_in_scope_entries(verdict_text, today=None):
    """In-scope entries in file order, each with its number and
    its unfenced body lines.

    Only judge findings under `## Findings` enter: a raw metrics
    record reaches the fix step through the finding that cites
    it, never on its own. `today` defaults to the current date.
    """
    today = today or date.today()
    entries = []
    current_entry = None
    is_findings_section = False
    for line in iter_lines_outside_fences(verdict_text):
        entry_start = ENTRY_START.match(line)
        if entry_start or line.startswith("## "):
            current_entry = None
            if not entry_start:
                is_findings_section = bool(FINDINGS_SECTION.match(line))
                continue
            tags = set(BRACKET_TAG.findall(entry_start["heading"]))
            if is_in_scope(tags, is_findings_section, today):
                current_entry = new_entry(entry_start)
                entries.append(current_entry)
        elif current_entry:
            current_entry["lines"].append(line)
    return entries


def list_dropped_titles(verdict_text):
    """Titles of the bullets under `## Dropped`, as the
    confirmation step writes them. An entry still in `##
    Findings` under one of these titles was dropped, so the fix
    step never applies it."""
    titles = set()
    is_dropped_section = False
    for line in iter_lines_outside_fences(verdict_text):
        if line.startswith("## "):
            is_dropped_section = bool(DROPPED_SECTION.match(line))
        elif is_dropped_section:
            dropped = DROPPED_BULLET.match(line)
            if dropped:
                titles.add(dropped["title"].strip())
    return titles


def has_unapplied_annotation(entry):
    return any(
        SKIPPED_ANNOTATION.match(line) or INVALID_ANNOTATION.match(line)
        for line in entry["lines"]
    )


def find_sites_file(entry):
    for line in entry["lines"]:
        sites_line = SITES_FILE_LINE.match(line)
        if sites_line:
            return sites_line["path"].strip()
    return None


def drop_entries_with_missing_sites_file(entries):
    """Entries whose **Sites file** exists or is absent, plus
    whether any entry was dropped for a missing file. Each drop
    prints `sites file missing: <path>` to stderr."""
    fixable_entries = []
    has_missing_sites_file = False
    for entry in entries:
        sites_file = find_sites_file(entry)
        if sites_file and not Path(sites_file).is_file():
            print(f"sites file missing: {sites_file}", file=sys.stderr)
            has_missing_sites_file = True
        else:
            fixable_entries.append(entry)
    return fixable_entries, has_missing_sites_file


def print_sites(entry):
    sites_file = find_sites_file(entry)
    if not sites_file:
        return
    for site in Path(sites_file).read_text(encoding="utf-8").splitlines():
        if site.strip():
            print(f"{entry['number']}\t{site}")


def list_ruling_problems(entry, checks, require_ruling=False):
    ruling_indexes = [
        index
        for index, line in enumerate(entry["lines"])
        if line.startswith(RULING_PREFIX)
    ]
    problems = []
    if len(ruling_indexes) > 1:
        problems.append("more than one **Standards check** line")
    for index in ruling_indexes:
        problems.extend(_list_single_ruling_problems(entry, index, checks))
    if require_ruling:
        problems.extend(list_required_ruling_problems(entry["lines"], ruling_indexes))
    return problems


def list_required_ruling_problems(lines, ruling_indexes):
    invalid_lines = [line for line in lines if INVALID_ANNOTATION.match(line)]
    if len(ruling_indexes) + len(invalid_lines) != 1:
        return ["expected exactly one explicit Fix, Skip, or INVALID ruling"]
    if invalid_lines:
        invalid = INVALID_RULING.fullmatch(invalid_lines[0])
        if invalid is None or not invalid["reason"].strip():
            return ["INVALID ruling needs a reason in parentheses"]
    skip_count = sum(bool(SKIPPED_ANNOTATION.match(line)) for line in lines)
    has_skip_ruling = bool(ruling_indexes and SKIP_RULING.fullmatch(lines[ruling_indexes[0]]))
    if skip_count != int(has_skip_ruling):
        return ["expected one SKIPPED annotation only for a Skip ruling"]
    return []


def _list_single_ruling_problems(entry, index, checks):
    line = entry["lines"][index]
    if FIX_RULING.fullmatch(line):
        return []
    skip = SKIP_RULING.match(line)
    if skip is None or not skip["rule"].strip():
        return [
            'expected Fix, Fix - <reason>, or Skip - "<rule>"; considered fix: <fix>'
        ]
    problems = []
    later_lines = entry["lines"][index + 1 :]
    if SKIPPED_RULING_LINE not in later_lines:
        problems.append(f"Skip has no {SKIPPED_RULING_LINE} line after it")
    if checks.INTERNAL_RULE_SOURCE.search(skip["rule"]):
        problems.append("Skip cites a rule source by name; quote the rule")
    return problems


def read_candidate_numbers(path):
    numbers = read_verdict(path).splitlines()
    unique_numbers = set(numbers)
    if not numbers or len(numbers) != len(unique_numbers) or any(
        not re.fullmatch(r"[0-9]+", number) for number in numbers
    ):
        print(f"{path}: expected a non-empty list of unique candidate numbers", file=sys.stderr)
        sys.exit(1)
    return unique_numbers


def check_rulings(entries, required_numbers):
    checks = load_finding_body_checks()
    entry_counts = Counter(entry["number"] for entry in entries)
    has_bad_ruling = False
    for number in sorted(required_numbers):
        if entry_counts[number] != 1:
            has_bad_ruling = True
            print(f"{number}: candidate must occur exactly once under ## Findings")
    for entry in entries:
        number = entry["number"]
        problems = list_ruling_problems(entry, checks, require_ruling=number in required_numbers)
        if problems:
            has_bad_ruling = True
            print(f"{number}: {'; '.join(problems)}")
    return 1 if has_bad_ruling else 0


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Print the numbers of the verdict entries the fix "
        "step applies, or validate the judge's rulings with --check."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--candidates",
        action="store_true",
        help="select judge candidates from a merged verdict with a Findings section",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="print one '<N>: <reason>' line per entry with a bad "
        "ruling and exit 1 when any is bad",
    )
    mode.add_argument(
        "--sites",
        action="store_true",
        help="print one '<N><TAB><site>' line per site the "
        "applied entries' **Sites file** lists",
    )
    parser.add_argument(
        "--candidates-file",
        help="with --check, require a ruling for every number from saved --candidates output",
    )
    parser.add_argument("verdict", help="path to a merged verdict_quality-gate_*.md")
    arguments = parser.parse_args()
    if arguments.candidates_file and not arguments.check:
        parser.error("--candidates-file requires --check")
    return arguments


def main():
    arguments = parse_arguments()
    verdict_text = read_verdict(arguments.verdict)
    if arguments.candidates and not any(
        FINDINGS_SECTION.match(line) for line in iter_lines_outside_fences(verdict_text)
    ):
        print(f"{arguments.verdict}: missing ## Findings section", file=sys.stderr)
        sys.exit(1)
    entries = list_in_scope_entries(verdict_text)
    if arguments.check:
        required_numbers = (
            read_candidate_numbers(arguments.candidates_file)
            if arguments.candidates_file
            else set()
        )
        sys.exit(check_rulings(entries, required_numbers))
    dropped_titles = list_dropped_titles(verdict_text)
    applied_entries = [
        entry
        for entry in entries
        if not has_unapplied_annotation(entry) and entry["title"] not in dropped_titles
    ]
    fixable_entries, has_missing_sites_file = drop_entries_with_missing_sites_file(
        applied_entries
    )
    if arguments.candidates and has_missing_sites_file:
        sys.exit(1)
    for entry in fixable_entries:
        if arguments.sites:
            print_sites(entry)
        else:
            print(entry["number"])
    sys.exit(1 if has_missing_sites_file else 0)


if __name__ == "__main__":
    main()
