#!/usr/bin/env python3
# risk-tier-file.py - write and match-check a risk-tier file.
#
# Usage:
#   risk-tier-file.py write --file <path> --tier <T> --sha <SHA>
#       [--concern <text>] [--reason <text> ...]
#
#   risk-tier-file.py check [--file <path>] --sha <SHA>
#       [--concern <text>]
#
# stdin: none.
#
# stdout: check prints the file's tier when the sha and the
#   trimmed concern text both match.
#
# exit: 0 on success, 2 on bad usage, 1 when check asks
#   for a re-rating.
#
#   Bad usage includes a write tier outside Low/Medium/High
#   or a sha that is not 40 lowercase hex characters; such
#   a write leaves no file behind.
#
#   Re-rating covers no file passed, file missing or
#   unreadable, no tier or sha line, tier outside
#   Low/Medium/High, and a mismatch.
#
#   stderr names the reason after "re-rate:".

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from quality_metrics.atomic_write import write_text_atomically


def _trim(concern):
    return (concern or "").strip()


# why: the prose checkers skip frontmatter, so the key lines
# inside it never read as a paragraph split across lines.
FRONTMATTER_FENCE = "---"


def _render(*, tier, sha, concern, reasons):
    lines = [
        FRONTMATTER_FENCE,
        f"tier: {tier}",
        f"sha: {sha}",
        f"concern: {json.dumps(_trim(concern), ensure_ascii=False)}",
        FRONTMATTER_FENCE,
        "",
        "## Reasons",
        "",
    ]
    if reasons:
        lines.append("\n\n".join(f"- {reason}" for reason in reasons))
    return "\n".join(lines) + "\n"


def _run_write(args):
    text = _render(
        tier=args.tier, sha=args.sha, concern=args.concern, reasons=args.reason
    )
    target = Path(args.file)
    write_text_atomically(target, text, f".{target.name}.")
    return 0


RE_RATE_EXIT = 1

TIERS = ("Low", "Medium", "High")


SHA_PATTERN = re.compile(r"[0-9a-f]{40}")


def _tier_word(value):
    if value not in TIERS:
        raise argparse.ArgumentTypeError(f'"{value}" is not one of {", ".join(TIERS)}')
    return value


def _full_sha(value):
    if not SHA_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError(
            f'sha "{value}" is not 40 lowercase hex characters'
        )
    return value


class ReRateNeeded(Exception):
    """The file cannot vouch for a tier; says why."""


def _read_text(file):
    if file is None:
        raise ReRateNeeded("no file was passed")
    path = Path(file)
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ReRateNeeded(f"the file is missing: {file}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise ReRateNeeded(f"the file is unreadable: {file} ({error})") from None


def _read_fields(file):
    fields = {}
    for line in _read_text(file).splitlines():
        key, separator, value = line.partition(": ")
        if separator and key in ("tier", "sha", "concern"):
            fields.setdefault(key, value)
    return fields


def _require_line(fields, key):
    if key not in fields:
        raise ReRateNeeded(f"the file has no {key} line")
    return fields[key]


def _parse_concern(line):
    try:
        return json.loads(line)
    except json.JSONDecodeError:
        raise ReRateNeeded("the file's concern line is not JSON") from None


def _matching_tier(args):
    fields = _read_fields(args.file)
    tier = _require_line(fields, "tier")
    sha = _require_line(fields, "sha")
    if tier not in TIERS:
        raise ReRateNeeded(f'the file\'s tier "{tier}" is not one of {", ".join(TIERS)}')
    file_concern = _parse_concern(_require_line(fields, "concern"))
    if sha != args.sha:
        raise ReRateNeeded("the file's sha differs from the caller's")
    if file_concern != _trim(args.concern):
        raise ReRateNeeded("the file's concern differs from the caller's")
    return tier


def _run_check(args):
    try:
        print(_matching_tier(args))
    except ReRateNeeded as reason:
        print(f"re-rate: {reason}", file=sys.stderr)
        return RE_RATE_EXIT
    return 0


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Write and match-check a risk-tier file."
    )
    modes = parser.add_subparsers(dest="mode", required=True)

    write = modes.add_parser("write")
    write.add_argument("--file", required=True)
    write.add_argument("--tier", required=True, type=_tier_word)
    write.add_argument("--sha", required=True, type=_full_sha)
    write.add_argument("--concern", default="")
    write.add_argument("--reason", action="append", default=[])
    write.set_defaults(run=_run_write)

    check = modes.add_parser("check")
    check.add_argument("--file", default=None)
    check.add_argument("--sha", required=True)
    check.add_argument("--concern", default="")
    check.set_defaults(run=_run_check)

    return parser


def main():
    args = _build_parser().parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
