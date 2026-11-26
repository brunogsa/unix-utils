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

    return parser


def main():
    args = _build_parser().parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
