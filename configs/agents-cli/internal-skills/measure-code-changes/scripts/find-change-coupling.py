#!/usr/bin/env python3
# find-change-coupling.py - List files that usually change with
# a changed file but are missing from this change.
#
# Usage:
#   find-change-coupling.py --repo <path> --base <ref>
#       [--head <ref>]
#
# stdin: unused
# stdout: one "change-coupling: ..." line per finding, else one
#         "no findings" or "no usable git history" line.
#
# stderr: a usage message or the failing git error
# exit: 0 checked, 2 bad input or git failure, 3 no history

import argparse
import importlib
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

# generated_paths lives in the shared scripts folder, three
# levels above this skill's scripts folder.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

generated_paths = importlib.import_module("generated_paths")

# "Most past commits" means more than half of the commits that
# touched either file of the pair also touched the other.
MIN_SHARED_COMMIT_SHARE = 0.5

# One shared commit is a coincidence, and a history with fewer
# commits than this cannot show a pair changing together twice.
MIN_SHARED_COMMITS = 2

EXIT_BAD_INPUT = 2
EXIT_NO_HISTORY = 3

# Separates commits in `git log --name-only` output, since file
# names never contain it.
COMMIT_SEPARATOR = "\x1e"


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="find-change-coupling.py",
        description="List files that usually change with a changed "
        "file but are missing from this change.",
    )
    parser.add_argument("--repo", required=True, help="repository path")
    parser.add_argument("--base", required=True, help="ref before the change")
    parser.add_argument("--head", default="HEAD", help="ref after the change")
    return parser


def _git(repo, *args):
    result = subprocess.run(
        ["git", "-C", repo, "-c", "core.quotepath=off", *args],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        sys.exit(EXIT_BAD_INPUT)
    return result.stdout


def _changed_files(repo, base, head):
    output = _git(repo, "diff", "--name-only", f"{base}...{head}")
    return set(output.splitlines())


def _files_at_head(repo, head):
    output = _git(repo, "ls-tree", "-r", "--name-only", head)
    return set(output.splitlines())


def _non_blank_lines(chunk):
    return {line for line in chunk.splitlines() if line}


def _files_per_past_commit(repo, base):
    output = _git(
        repo, "log", "--name-only", f"--format=tformat:{COMMIT_SEPARATOR}", base
    )
    chunks = output.split(COMMIT_SEPARATOR)[1:]
    return [_non_blank_lines(chunk) for chunk in chunks]


class LeftOutFile(NamedTuple):
    left_out: str
    changed: str
    shared_commits: int
    commits_touching_either: int


def _left_out_files(past_commits, changed, files_at_head):
    touches = Counter()
    shared = Counter()
    for files in past_commits:
        touches.update(files)
        for changed_file in files & changed:
            for other in (files - changed) & files_at_head:
                shared[(changed_file, other)] += 1

    findings = []
    for (changed_file, other), shared_count in sorted(shared.items()):
        touching_either = touches[changed_file] + touches[other] - shared_count
        is_habit = (
            shared_count >= MIN_SHARED_COMMITS
            and shared_count / touching_either > MIN_SHARED_COMMIT_SHARE
        )
        if is_habit:
            findings.append(
                LeftOutFile(other, changed_file, shared_count, touching_either)
            )
    return findings


def _without_generated_files(findings, repo):
    """Drop a finding when either file is a lockfile or
    generated, since such a file changes with its source on
    every change and says nothing about a missed edit."""
    paths = {file for finding in findings
             for file in (finding.left_out, finding.changed)}
    kept = set(generated_paths.filter_included(sorted(paths), Path(repo)))
    return [
        finding for finding in findings
        if finding.left_out in kept and finding.changed in kept
    ]


def main():
    args = _build_parser().parse_args()
    past_commits = _files_per_past_commit(args.repo, args.base)
    if len(past_commits) < MIN_SHARED_COMMITS:
        print(
            "change-coupling: no usable git history before "
            f"{args.base} ({len(past_commits)} commit); "
            "co-changed files were not checked"
        )
        return EXIT_NO_HISTORY

    changed = _changed_files(args.repo, args.base, args.head)
    files_at_head = _files_at_head(args.repo, args.head)
    findings = _without_generated_files(
        _left_out_files(past_commits, changed, files_at_head), args.repo
    )
    for finding in findings:
        print(
            f"change-coupling: {finding.left_out} changed with "
            f"{finding.changed} in {finding.shared_commits} of "
            f"{finding.commits_touching_either} past commits touching "
            "either, but is not in this change"
        )
    if not findings:
        print("change-coupling: no findings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
