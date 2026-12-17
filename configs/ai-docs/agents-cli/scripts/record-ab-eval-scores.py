#!/usr/bin/env python3
import argparse
import json
import re
import sys
from pathlib import Path

LABELS = ("X", "Y")
READER_NUMBERS = ("1", "2")
SCORE_FIELDS = ("coverage", "loyalty")
SCORE_VALUES = ("0", "1", "2", "3")
SCORES_FILE = "scores.md"
COMPREHENSION_FILE = "comprehension.md"
OUTPUT_FILE = "scores.json"
FINDINGS_HEADING = "## Findings"
SEVERITIES = {"important": "[Important]", "nit": "[Nit]"}
SCORE_LINE = re.compile(r"(X|Y) (coverage|loyalty):\s*(.*)")
ACCURACY_LINE = re.compile(r"(X|Y):\s*(.*)")
ACCURACY_VALUE = re.compile(r"(\d+)/(\d+)")
FINDING_HEADING = re.compile(r"### \d+\..*")
EFFORT_VALUE = re.compile(r"(\d+),(\d+)")


class UsageError(Exception):
    pass


class RefusingArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(f"{message}. See --help.")


def print_help():
    print("""record-ab-eval-scores.py - Record one blind A/B eval pack's scores in <pack>/scores.json

Usage:
  record-ab-eval-scores.py <pack> --verdict-x <path> --verdict-y <path>
                           --effort X-1=<tokens>,<tool_calls> --effort X-2=...
                           --effort Y-1=... --effort Y-2=...

Reads:
  <pack>/scores.md         spec judge reply: "X coverage: <0-3>", "X loyalty: <0-3>",
                           "Y coverage: <0-3>", "Y loyalty: <0-3>", each exactly once
  <pack>/comprehension.md  comprehension judge reply: "X: <correct>/<total>",
                           "Y: <correct>/<total>", total above 0, correct at most total
  --verdict-x/-y           each label's /quality-gate verdict; counts the "### <n>. ..."
                           headings under "## Findings" carrying [Important] or [Nit]
  --effort                 one per reader X-1, X-2, Y-1, Y-2: non-negative integers

Never reads <pack>/key.json: the scores are recorded before unblinding.

Writes <pack>/scores.json once; it refuses to overwrite an existing one:
  {
    "X": {
      "coverage": <0-3>,               spec judge coverage score
      "loyalty": <0-3>,                spec judge loyalty score
      "important": <int>,              [Important] findings in the verdict
      "nit": <int>,                    [Nit] findings in the verdict
      "comprehension_correct": <int>,  comprehension answers judged correct
      "comprehension_total": <int>,    comprehension questions asked
      "readers": [                     reader 1, then reader 2
        {"tokens": <int>, "tool_calls": <int>},
        {"tokens": <int>, "tool_calls": <int>}
      ]
    },
    "Y": { same fields }
  }

stderr: on refusal, the file and the line or field that failed
exit: 0 on success, 1 on bad input or an existing scores.json, writing nothing""")


def parse_args(args):
    parser = RefusingArgumentParser(add_help=False)
    parser.add_argument("pack", type=Path)
    parser.add_argument("--verdict-x", dest="verdict_x", required=True, type=Path)
    parser.add_argument("--verdict-y", dest="verdict_y", required=True, type=Path)
    parser.add_argument("--effort", action="append", default=[])
    return parser.parse_args(args)


def read_text(path):
    try:
        return path.read_text()
    except OSError as error:
        raise UsageError(f"{path}: cannot read: {error}") from error


def get_judge_scores(path):
    scores = {}
    for line in read_text(path).splitlines():
        match = SCORE_LINE.fullmatch(line.strip())
        if not match:
            continue
        label, field, value = match.groups()
        name = f"{label} {field}"
        if (label, field) in scores:
            raise UsageError(f"{path}: '{name}' must appear once; it is repeated")
        if value not in SCORE_VALUES:
            raise UsageError(f"{path}: '{name}' must be 0-3; got '{line.strip()}'")
        scores[(label, field)] = int(value)
    for label in LABELS:
        for field in SCORE_FIELDS:
            if (label, field) not in scores:
                raise UsageError(f"{path}: missing line '{label} {field}: <0-3>'")
    return scores


def get_accuracy(path):
    accuracy = {}
    for line in read_text(path).splitlines():
        match = ACCURACY_LINE.fullmatch(line.strip())
        if not match:
            continue
        label, value = match.groups()
        if label in accuracy:
            raise UsageError(f"{path}: '{label}:' must appear once; it is repeated")
        accuracy[label] = get_accuracy_value(path, line.strip(), value)
    for label in LABELS:
        if label not in accuracy:
            raise UsageError(f"{path}: missing line '{label}: <correct>/<total>'")
    return accuracy


def get_accuracy_value(path, line, value):
    match = ACCURACY_VALUE.fullmatch(value)
    if not match:
        raise UsageError(f"{path}: '{line}' must read '<correct>/<total>'")
    correct, total = int(match.group(1)), int(match.group(2))
    if total == 0 or correct > total:
        raise UsageError(f"{path}: '{line}' must have a total above 0 and correct at most total")
    return correct, total


def get_findings_section(path):
    lines = read_text(path).splitlines()
    if FINDINGS_HEADING not in lines:
        raise UsageError(f"{path}: no '{FINDINGS_HEADING}' section")
    start = lines.index(FINDINGS_HEADING) + 1
    section = []
    for line in lines[start:]:
        if line.startswith("## "):
            break
        section.append(line)
    return section


def get_finding_counts(path):
    headings = [line for line in get_findings_section(path) if FINDING_HEADING.fullmatch(line)]
    return {
        name: sum(1 for heading in headings if marker in heading)
        for name, marker in SEVERITIES.items()
    }


def get_reader_efforts(efforts):
    readers = {f"{label}-{number}" for label in LABELS for number in READER_NUMBERS}
    recorded = {}
    for effort in efforts:
        reader, _, value = effort.partition("=")
        if reader not in readers:
            raise UsageError(f"--effort '{effort}': reader '{reader}' must be one of {', '.join(sorted(readers))}")
        if reader in recorded:
            raise UsageError(f"--effort {reader} must be given once; it is repeated")
        match = EFFORT_VALUE.fullmatch(value)
        if not match:
            raise UsageError(f"--effort '{effort}' must read <reader>=<tokens>,<tool_calls> with non-negative integers")
        recorded[reader] = {"tokens": int(match.group(1)), "tool_calls": int(match.group(2))}
    missing = sorted(readers - recorded.keys())
    if missing:
        raise UsageError(f"--effort missing for reader {', '.join(missing)}")
    return recorded


def get_scores(options):
    judge_scores = get_judge_scores(options.pack / SCORES_FILE)
    accuracy = get_accuracy(options.pack / COMPREHENSION_FILE)
    verdicts = {"X": options.verdict_x, "Y": options.verdict_y}
    finding_counts = {label: get_finding_counts(verdicts[label]) for label in LABELS}
    efforts = get_reader_efforts(options.effort)
    return {
        label: {
            "coverage": judge_scores[(label, "coverage")],
            "loyalty": judge_scores[(label, "loyalty")],
            **finding_counts[label],
            "comprehension_correct": accuracy[label][0],
            "comprehension_total": accuracy[label][1],
            "readers": [efforts[f"{label}-{number}"] for number in READER_NUMBERS],
        }
        for label in LABELS
    }


def record_scores(options):
    output = options.pack / OUTPUT_FILE
    if output.exists():
        raise UsageError(f"{output} already exists; scores are recorded once, so re-record in a fresh pack")
    scores = get_scores(options)
    try:
        with output.open("x") as file:
            file.write(json.dumps(scores, indent=2) + "\n")
    except OSError as error:
        raise UsageError(f"{output}: cannot write: {error}") from error
    return output


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    try:
        print(record_scores(parse_args(args)))
    except UsageError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
