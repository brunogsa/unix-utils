#!/usr/bin/env python3
import subprocess
import sys
from pathlib import Path

from lib.hook_vendor_adapter import read_payload_or_empty
from lib.stop_hook_contract import is_reentered_stop, print_block

CHECKER = Path(__file__).resolve().parent / "check-rename-references.py"
DANGLING_REFERENCE_EXIT_CODE = 1
FAIL_LINE_PREFIX = "FAIL:"
ALLOWED = 0


def get_dangling_reference_fail_lines(args):
    result = subprocess.run(
        [sys.executable, str(CHECKER), *args],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False,
    )
    if result.returncode != DANGLING_REFERENCE_EXIT_CODE:
        return []
    lines = result.stdout.decode("utf-8", "replace").split("\n")
    return [line for line in lines if line.startswith(FAIL_LINE_PREFIX)]


def main(args, stdin=sys.stdin.buffer):
    if is_reentered_stop(read_payload_or_empty(stdin)) or not CHECKER.is_file():
        return ALLOWED
    fail_lines = get_dangling_reference_fail_lines(args)
    if fail_lines:
        print_block(
            "check-rename-references.py found a dangling script reference -- "
            + "\n".join(fail_lines)
            + ". Fix the reference, then confirm with: check-rename-references.py (exit 0 = clean)."
        )
    return ALLOWED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
