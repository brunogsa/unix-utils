#!/usr/bin/env python3
"""check-delivery-report.py - flag stale, dead and unproven
proof in a delivery report.

Usage:
  check-delivery-report.py <delivery-report.md>

stdin: unused
stdout: one `<kind>: <subject> - <reason>` line per finding,
        kind being stale, unknown, dead, unstamped or unproven
stderr: a diagnostic on a usage error or a run outside git
exit: 0 clean; 1 at least one finding; 2 usage error, missing
      report, or not run inside a git repository
"""

import argparse
import fnmatch
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import NamedTuple

TEST_GLOBS = (
    "**/tests/**",
    "**/*.test.*",
    "**/test-*.sh",
    "**/test_*.py",
    "**/*_test.py",
)
DOC_GLOBS = ("*.md", "docs/**", "README*")
HARNESS_LOADED_DOCS = ("AGENTS.md", "CLAUDE.md")

# Legacy evidences/ folder: drop after 2027-03-18, once old
# checkouts are merged.
EVIDENCE_LINK = re.compile(r"(?:proofs|evidences)/[^\s)\]>\"'`]+")
STAMPED_NAME = re.compile(r"^([0-9a-f]{7})(-dirty)?-")
CHANGELOG_HEADING = re.compile(r"^(#+)\s+.*changelog", re.IGNORECASE)
HEADING = re.compile(r"^(#+)\s")
BULLET = re.compile(r"^\s*[-*]\s+(.*)$")
UNPROVEN_MARKER = re.compile(r"NOT PROVEN|PENDING AFTER DEPLOY")
PATH_LINE_CITATION = re.compile(r"[\w./-]*\w\.\w+:\d+")


class Finding(NamedTuple):
    kind: str
    subject: str
    reason: str


def matches_glob(pattern_parts, path_parts):
    if not pattern_parts:
        return not path_parts
    head, rest = pattern_parts[0], pattern_parts[1:]
    if head == "**":
        return any(
            matches_glob(rest, path_parts[skipped:])
            for skipped in range(len(path_parts) + 1)
        )
    return (
        bool(path_parts)
        and fnmatch.fnmatchcase(path_parts[0], head)
        and matches_glob(rest, path_parts[1:])
    )


def matches_any_glob(path, globs):
    path_parts = PurePosixPath(path).parts
    return any(matches_glob(PurePosixPath(glob).parts, path_parts) for glob in globs)


def is_test_or_doc(path):
    if path in HARNESS_LOADED_DOCS:
        return False
    return matches_any_glob(path, TEST_GLOBS + DOC_GLOBS)


def run_git(*args):
    return subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        errors="surrogateescape",
    )


def is_inside_git_repo():
    return run_git("rev-parse", "--is-inside-work-tree").returncode == 0


def first_code_path_since(stamp):
    log = run_git(
        "log", "--format=", "--diff-merges=combined", "--name-only",
        "--no-renames", "--no-relative", "-z", f"{stamp}..HEAD", "--",
    )
    log.check_returncode()
    code_path = first_code_path(log.stdout)
    if code_path is not None:
        return code_path
    diff = run_git(
        "diff", "--name-only", "--no-renames", "--no-relative",
        "-z", stamp, "HEAD", "--",
    )
    diff.check_returncode()
    return first_code_path(diff.stdout)


def first_code_path(git_paths):
    return next(
        (path for path in git_paths.split("\0") if path and not is_test_or_doc(path)),
        None,
    )


def extract_evidence_links(report_text):
    links = [match.group(0).rstrip(".,;:") for match in EVIDENCE_LINK.finditer(report_text)]
    return list(dict.fromkeys(links))


def extract_changelog_claims(report_text):
    claims = []
    heading_level = None
    for line in report_text.splitlines():
        heading = HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            if CHANGELOG_HEADING.match(line):
                heading_level = level
            elif heading_level is not None and level <= heading_level:
                heading_level = None
            continue
        bullet = BULLET.match(line)
        if heading_level is not None and bullet:
            claims.append(bullet.group(1))
    return claims


def has_proof(claim):
    _, _, proof = claim.partition(" - proof:")
    return bool(
        EVIDENCE_LINK.search(claim)
        or UNPROVEN_MARKER.search(claim)
        or PATH_LINE_CITATION.search(proof)
    )


def check_claim(claim):
    if has_proof(claim):
        return []
    reason = (
        "no proof - needs a proofs/ link, a NOT PROVEN or "
        "PENDING AFTER DEPLOY line, or a path:line citation"
    )
    return [Finding("unproven", claim, reason)]


def check_stamp_ancestry(link, stamp):
    ancestry = run_git("merge-base", "--is-ancestor", stamp, "HEAD").returncode
    if ancestry == 0:
        code_path = first_code_path_since(stamp)
        if code_path is None:
            return []
        return [Finding("stale", link, f"{code_path} changed after commit {stamp}")]
    if ancestry == 1:
        return [Finding("stale", link, f"commit {stamp} is not an ancestor of HEAD")]
    return [Finding("unknown", link, f"git cannot resolve commit {stamp}")]


def check_proof(link, report_dir):
    if not (report_dir / link).is_file():
        return [Finding("dead", link, "file is missing")]
    stamped = STAMPED_NAME.match(PurePosixPath(link).name)
    if not stamped:
        return [Finding("unstamped", link, "file name carries no commit stamp")]
    stamp, is_dirty = stamped.group(1), stamped.group(2)
    if is_dirty:
        return [Finding("stale", link, f"commit {stamp} capture ran on a dirty working tree")]
    return check_stamp_ancestry(link, stamp)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Flag stale, dead and unproven proof in a delivery report.",
        epilog="Exit: 0 clean, 1 finding, 2 usage or git error.",
    )
    parser.add_argument("report", help="path to the delivery report .md")
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    report = Path(args.report)
    if not report.is_file():
        print(f"check-delivery-report.py: delivery report not found: {report}", file=sys.stderr)
        return 2
    if not is_inside_git_repo():
        print("check-delivery-report.py: not inside a git repository", file=sys.stderr)
        return 2

    report_text = report.read_text()
    findings = []
    try:
        for link in extract_evidence_links(report_text):
            findings += check_proof(link, report.parent)
    except subprocess.CalledProcessError as error:
        print(f"check-delivery-report.py: cannot read git history: {error.stderr.strip()}", file=sys.stderr)
        return 2
    for claim in extract_changelog_claims(report_text):
        findings += check_claim(claim)

    for finding in findings:
        print(f"{finding.kind}: {finding.subject} - {finding.reason}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
