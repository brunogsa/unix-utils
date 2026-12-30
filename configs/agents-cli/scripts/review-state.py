#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import sys
from typing import NoReturn, Protocol

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from review.decisions import dispatch, saved_decision
from review.history import parse_json, validate_record


class _TextWriter(Protocol):
    def write(self, text: str, /) -> object: ...


class ReviewParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ValueError(f"{message}. See --help.")

    def print_help(self, file: _TextWriter | None = None) -> None:
        print(self.format_help(), end="", file=file)


def parse_arguments() -> argparse.Namespace:
    parser = ReviewParser(
        description="Print the review decision as JSON without changing the record.",
        allow_abbrev=False,
    )
    parser.add_argument("record", type=Path, help="Saved review JSON file or - for standard input")
    parser.add_argument("--expected-assignment", required=True, type=Path, help="Independent assignment JSON file")
    parser.add_argument("--actual-revision", required=True, help="Current revision of the reviewed artifact")
    return parser.parse_args()


def main() -> int:
    try:
        args = parse_arguments()
        text = sys.stdin.read() if str(args.record) == "-" else args.record.read_text(encoding="utf-8")
        expected = parse_json(args.expected_assignment.read_text(encoding="utf-8"))
        history = validate_record(parse_json(text), expected_assignment=expected, actual_revision=args.actual_revision)
        decision = saved_decision(history)
    except (OSError, ValueError, RecursionError) as error:
        print(error, file=sys.stderr)
        return 1
    response: dict = decision._asdict()
    if decision.result == "pending" and history.rounds:
        response["dispatch"] = dispatch(history=history, decision=decision)
    print(json.dumps(response))
    return 0


if __name__ == "__main__":
    sys.exit(main())
