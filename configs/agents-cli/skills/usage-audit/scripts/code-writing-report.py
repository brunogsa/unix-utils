#!/usr/bin/env python3
# code-writing-report.py - Print the code-writing report.
#
# Usage:
#   code-writing-report.py [--transcripts-root DIR]
#     [--counts FILE] [--caps-root DIR ...]
#
# stdin: none.
#
# stdout: one row per code-writing skill and mode with its
# defect count and capped measures, then each skill's
# 90th-percentile line.
#
# exit: 0 on success, 1 when the counts file is unreadable.

import argparse
import importlib
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

code_writing_inputs = importlib.import_module("code_writing_inputs")
code_writing_report = importlib.import_module("code_writing_report")
review_measures_report = importlib.import_module(
    "review_measures_report")
review_runs = importlib.import_module("review_runs")

CLAUDE_DIR = SCRIPT_DIR.parents[2]
DEFAULT_TRANSCRIPTS_ROOT = Path("~/.claude/projects").expanduser()
DEFAULT_COUNTS = SCRIPT_DIR.parent / "usage-history" / "review-counts.json"
DEFAULT_CAPS_ROOTS = [CLAUDE_DIR / "skills", CLAUDE_DIR / "agents"]
NO_RUNS_TEXT = "no code-writing runs found in the transcripts"


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Print the code-writing skills' report.")
    parser.add_argument(
        "--transcripts-root", type=Path, default=DEFAULT_TRANSCRIPTS_ROOT)
    parser.add_argument("--counts", type=Path, default=DEFAULT_COUNTS)
    parser.add_argument(
        "--caps-root", type=Path, action="append", dest="caps_roots")
    return parser.parse_args(argv)


def read_caps(caps_roots):
    skill_caps = importlib.import_module("skill_caps")
    collected = skill_caps.collect_caps(caps_roots)
    return review_measures_report._read_report_caps(collected)


def main(argv=None, out=sys.stdout):
    args = parse_args(argv)
    store = review_runs.learning_store()
    try:
        counts = store.read_counts(args.counts)
    except store.StoreError as error:
        print(error, file=sys.stderr)
        return 1
    paths = sorted(args.transcripts_root.glob("*/*.jsonl"))
    runs, defects, nested = code_writing_inputs.build_inputs(paths, counts)
    if not runs:
        print(NO_RUNS_TEXT, file=out)
        return 0
    caps = read_caps(args.caps_roots or DEFAULT_CAPS_ROOTS)
    print(code_writing_report.render_report(
        runs, defects, caps, nested), file=out)
    print("\n".join(code_writing_report.backfill_lines(
        runs, defects, code_writing_report.DEFECT_SKILLS)), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
