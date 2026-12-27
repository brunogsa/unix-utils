#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from review.decisions import decide
from review.history import parse_json, validate_record


def main() -> int:
    parser = argparse.ArgumentParser(description="Print the review decision as JSON without changing the record.")
    parser.add_argument("record", type=Path, help="Saved review JSON file or - for standard input")
    parser.add_argument("--expected-assignment", required=True, type=Path, help="Independent assignment JSON file")
    parser.add_argument("--actual-revision", required=True, help="Current revision of the reviewed artifact")
    args = parser.parse_args()
    try:
        text = sys.stdin.read() if str(args.record) == "-" else args.record.read_text(encoding="utf-8")
        expected = parse_json(args.expected_assignment.read_text(encoding="utf-8"))
        history = validate_record(parse_json(text), expected_assignment=expected, actual_revision=args.actual_revision)
        decision = decide(history)
    except (OSError, ValueError, RecursionError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(decision._asdict()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
