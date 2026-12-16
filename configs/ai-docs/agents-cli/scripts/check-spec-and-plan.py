#!/usr/bin/env python3
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description="Validate planning documents or check coverage.")
    parser.add_argument("operation", choices=("coverage", "validate", "check-ac-coverage"))
    parser.add_argument("documents", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    scripts = Path(__file__).resolve().parents[1] / "skills/check-spec-and-plan/scripts"
    try:
        if args.operation == "validate":
            return subprocess.run([scripts / "check-deterministic-gates.py", *args.documents]).returncode
        if args.operation == "check-ac-coverage":
            if len(args.documents) != 2:
                parser.error("check-ac-coverage requires PLAN SPEC")
            return subprocess.run([scripts / "check-ac-coverage.py", *args.documents]).returncode
        return run_coverage(
            scripts=scripts, documents=args.documents, bad_usage=parser.error,
        )
    except OSError as error:
        print(error, file=sys.stderr)
        return 2


def run_coverage(*, scripts, documents, bad_usage):
    if len(documents) not in (1, 2):
        bad_usage("coverage requires PLAN [SPEC]")
    for document in documents:
        if not Path(document).is_file():
            bad_usage(f"file not found: {document}")
    checks = [[scripts / "check-test-distribution.py", documents[0]]]
    if len(documents) == 2:
        checks.append([scripts / "check-ac-coverage.py", *documents])
    status = 0
    for check in checks:
        try:
            code = subprocess.run(check).returncode
        except OSError as error:
            print(error, file=sys.stderr)
            code = 2
        if code == 1:
            status = 1
        elif code and status == 0:
            status = 2
    return status


if __name__ == "__main__":
    sys.exit(main())
