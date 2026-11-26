#!/usr/bin/env python3
# risk-tier-file.py - write and match-check a risk-tier file.
#
# Usage:
#   risk-tier-file.py write --file <path> --tier <T> --sha <SHA>
#       [--concern <text>] [--reason <text> ...]
#
#   risk-tier-file.py check --file <path> --sha <SHA>
#       [--concern <text>]
#
# stdin: none.
#
# stdout: check prints the file's tier when the sha and the
#   trimmed concern text both match.
#
# exit: 0 on success, 1 when check finds a mismatch,
#   2 on bad usage.

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path


def _trim(concern):
    return (concern or "").strip()


def _render(tier, sha, concern, reasons):
    lines = [
        f"tier: {tier}",
        f"sha: {sha}",
        f"concern: {json.dumps(_trim(concern), ensure_ascii=False)}",
        "",
        "## Reasons",
        "",
        *[f"- {reason}" for reason in reasons],
    ]
    return "\n".join(lines) + "\n"


def _replace_atomically(path, text):
    # Same-directory temp file keeps os.replace atomic.
    handle, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=path.name, suffix=".tmp"
    )
    with os.fdopen(handle, "w", encoding="utf-8") as temp_file:
        temp_file.write(text)
    os.replace(temp_name, path)


def _run_write(args):
    text = _render(args.tier, args.sha, args.concern, args.reason)
    _replace_atomically(Path(args.file), text)
    return 0


def _read_fields(path):
    fields = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition(": ")
        if separator and key in ("tier", "sha", "concern"):
            fields.setdefault(key, value)
    return fields


def _run_check(args):
    fields = _read_fields(Path(args.file))
    file_concern = json.loads(fields["concern"])
    if fields["sha"] != args.sha or file_concern != _trim(args.concern):
        print("re-rate: the file does not match", file=sys.stderr)
        return 1
    print(fields["tier"])
    return 0


def _build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)

    write = modes.add_parser("write")
    write.add_argument("--file", required=True)
    write.add_argument("--tier", required=True)
    write.add_argument("--sha", required=True)
    write.add_argument("--concern", default="")
    write.add_argument("--reason", action="append", default=[])
    write.set_defaults(run=_run_write)

    check = modes.add_parser("check")
    check.add_argument("--file", required=True)
    check.add_argument("--sha", required=True)
    check.add_argument("--concern", default="")
    check.set_defaults(run=_run_check)

    return parser


def main():
    args = _build_parser().parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
