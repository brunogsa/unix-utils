#!/usr/bin/env python3

import os
import subprocess
import sys

ORIGIN_REFS = "refs/remotes/origin/"


def main(args: list[str]) -> int:
    if args in (["--help"], ["-h"]):
        print_help()
        return 0
    if args:
        print("Expected no arguments. See --help.", file=sys.stderr)
        return 2

    ref = find_base_ref()
    if not ref:
        return 1
    sys.stdout.buffer.write(os.fsencode(ref) + b"\n")
    return 0


def find_base_ref() -> str:
    origin_head = git_output("symbolic-ref", f"{ORIGIN_REFS}HEAD")
    candidates = ["refs/heads/main", "refs/heads/master"]
    if origin_head.startswith(ORIGIN_REFS):
        candidates.insert(0, origin_head)

    for ref in candidates:
        oid = git_output("show-ref", "--hash", "--verify", ref)
        if oid and git_output("rev-parse", "--verify", "--quiet", f"{oid}^{{commit}}"):
            return git_output("rev-parse", "--abbrev-ref=strict", ref) or ref
    return ""


def git_output(*args: str) -> str:
    try:
        result = subprocess.run(["git", *args], capture_output=True, check=False)
    except FileNotFoundError:
        return ""
    return os.fsdecode(result.stdout).rstrip("\n") if result.returncode == 0 else ""


def print_help() -> None:
    print("""resolve-base-ref.py - Print the current Git repository's base ref

Usage:
  resolve-base-ref.py

Try the branch tracked by origin/HEAD, then local main, then local master.
Print the shortest ref that unambiguously names that branch.

exit: 0 for a ref, 1 when no base resolves, 2 for invalid arguments""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
