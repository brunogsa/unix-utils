#!/usr/bin/env python3
# risk-tier-file.py - write and match-check a risk-tier file.
#
# stdin: none.
#
# stdout: check prints the file's tier when the sha and the
#   trimmed concern text match, as does the evidence basis
#   when supplied.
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
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

if TYPE_CHECKING:
    from ....scripts.quality_metrics.atomic_write import write_text_atomically
else:
    from quality_metrics.atomic_write import write_text_atomically


def _trim(concern):
    return (concern or "").strip()


# why: the prose checkers skip frontmatter, so the key lines
# inside it never read as a paragraph split across lines.
FRONTMATTER_FENCE = "---"


def _render(*, tier, sha, concern, basis, reasons):
    lines = [
        FRONTMATTER_FENCE,
        f"tier: {tier}",
        f"sha: {sha}",
        f"concern: {json.dumps(_trim(concern), ensure_ascii=False)}",
        *([f"basis: {basis}"] if basis else []),
        FRONTMATTER_FENCE,
        "",
        "## Reasons",
        "",
    ]
    lines.append("\n\n".join(f"- {reason}" for reason in reasons))
    return "\n".join(lines) + "\n"


def _run_write(args):
    text = _render(
        tier=args.tier, sha=args.sha, concern=args.concern,
        basis=args.basis, reasons=args.reason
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


def _evidence_digest(value):
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("expected a lowercase SHA-256 evidence digest")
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


def _read_fields(text):
    fields = {}
    for line in text.split("\n"):
        key, separator, value = line.partition(": ")
        if separator and key in ("tier", "sha", "concern", "basis"):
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
    metadata, _, reasons = _read_text(args.file).partition("\n## Reasons\n")
    fields = _read_fields(metadata)
    tier = _require_line(fields, "tier")
    sha = _require_line(fields, "sha")
    if tier not in TIERS:
        raise ReRateNeeded(f'the file\'s tier "{tier}" is not one of {", ".join(TIERS)}')
    file_concern = _parse_concern(_require_line(fields, "concern"))
    if sha != args.sha:
        raise ReRateNeeded("the file's sha differs from the caller's")
    if file_concern != _trim(args.concern):
        raise ReRateNeeded("the file's concern differs from the caller's")
    if args.basis is not None and fields.get("basis") != args.basis:
        raise ReRateNeeded("the evidence basis differs from the caller\'s")
    bullets = reasons.partition("\n## ")[0].splitlines()
    has_reason = any(line.startswith("- ") and line[2:].strip() for line in bullets)
    if not has_reason:
        raise ReRateNeeded("the file needs a nonblank reason")
    return tier


def _run_score(args):
    product = args.likelihood * args.consequence
    if product <= 2:
        print("Low")
    elif product <= 4:
        print("Medium")
    else:
        print("High")
    return 0


def _run_check(args):
    try:
        print(_matching_tier(args))
    except ReRateNeeded as reason:
        print(f"re-rate: {reason}", file=sys.stderr)
        return RE_RATE_EXIT
    return 0


def _nonblank_reason(value):
    reason = value.strip()
    if not reason:
        raise argparse.ArgumentTypeError("expected a nonblank reason")
    return reason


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
    write.add_argument("--basis", type=_evidence_digest)
    write.add_argument("--reason", action="append", required=True, type=_nonblank_reason)
    write.set_defaults(run=_run_write)

    check = modes.add_parser("check")
    check.add_argument("--file", default=None)
    check.add_argument("--sha", required=True)
    check.add_argument("--concern", default="")
    check.add_argument("--basis", type=_evidence_digest)
    check.set_defaults(run=_run_check)

    score = modes.add_parser("score")
    score.add_argument("--likelihood", required=True, type=int, choices=(1, 2, 3))
    score.add_argument("--consequence", required=True, type=int, choices=(1, 2, 3))
    score.set_defaults(run=_run_score)

    return parser


def main():
    args = _build_parser().parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
