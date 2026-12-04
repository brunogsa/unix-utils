#!/usr/bin/env python3
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

DIGEST_LINE = re.compile(r"^e2e-sha256:\s*([0-9a-f]{64})\s*$", re.MULTILINE)
UNFREEZE_PREFIX = "unfreeze(e2e):"
DELETED_STATUS = "D"


class CheckFailure(Exception):
    pass


def print_help():
    print("""check-e2e-hash-lock.py - enforce the top-down TDD e2e hash lock

Usage:
  check-e2e-hash-lock.py <base>..<head> [--repo DIR]

A commit in the range whose message carries `e2e-sha256: <digest>`
freezes the file it changed whose committed bytes have that sha256.
A later commit may change a frozen file only when its subject starts
`unfreeze(e2e):` followed by a reason, and, unless it deletes the
file, its message records the file's new `e2e-sha256:` line.

  --repo  repository to read; defaults to the current directory

stdout: JSON {"violations": [{"file", "commit", "subject", "reason"}],
        "unfreeze_commits": [{"commit", "subject"}]}, oldest first
stderr: a diagnostic on a usage error or a failed check
exit: 0 no violation; 1 a violation, or git missing, a bad range or
      an unreadable file; 2 usage error""")


def parse_args(args):
    repo = "."
    positional = []
    remaining = list(args)
    while remaining:
        arg = remaining.pop(0)
        if arg == "--repo" and remaining:
            repo = remaining.pop(0)
        elif arg.startswith("-"):
            return None
        else:
            positional.append(arg)
    if len(positional) != 1:
        return None
    base, separator, head = positional[0].partition("..")
    if not (separator and base and head) or head.startswith("."):
        return None
    return {"range": positional[0], "repo": repo}


def git(repo, *args):
    try:
        result = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    except FileNotFoundError as error:
        raise CheckFailure(f"git is not installed: {error}") from error
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", errors="replace").strip()
        raise CheckFailure(f"git {' '.join(args)} failed: {stderr}")
    return result.stdout


def list_commits(repo, commit_range):
    output = git(repo, "rev-list", "--reverse", "--topo-order", commit_range).decode()
    return output.split()


def read_changes(repo, sha):
    """Return (status, path) pairs for each file the commit changed
    against its first parent."""
    output = git(repo, "diff-tree", "-r", "--root", "--no-commit-id", "--no-renames", "--name-status", "-z", sha)
    fields = output.decode("utf-8", errors="surrogateescape").split("\0")
    return list(zip(fields[0:-1:2], fields[1::2]))


def file_digest(repo, sha, path):
    return hashlib.sha256(git(repo, "cat-file", "blob", f"{sha}:{path}")).hexdigest()


def is_unfreeze(subject):
    return subject.startswith(UNFREEZE_PREFIX) and subject[len(UNFREEZE_PREFIX):].strip() != ""


def violation(file, commit, reason):
    return {"file": file, "commit": commit["sha"], "subject": commit["subject"], "reason": reason}


def check_frozen_changes(commit, frozen, recorded_files):
    violations = []
    for status, path in commit["changes"]:
        if path not in frozen:
            continue
        if not is_unfreeze(commit["subject"]):
            violations.append(violation(path, commit, f"frozen e2e file changed outside an `{UNFREEZE_PREFIX} <reason>` commit"))
        elif status != DELETED_STATUS and path not in recorded_files:
            violations.append(violation(path, commit, "unfreeze commit records no `e2e-sha256:` line for the file's new bytes"))
    return violations


def match_recorded_digests(repo, commit):
    """Return the files whose bytes match a recorded digest, and a
    violation for each digest that matches none of them."""
    digests = DIGEST_LINE.findall(commit["message"])
    if not digests:
        return set(), []
    present_paths = [path for status, path in commit["changes"] if status != DELETED_STATUS]
    digest_by_path = {path: file_digest(repo, commit["sha"], path) for path in present_paths}
    recorded_files = {path for path, value in digest_by_path.items() if value in digests}
    matched_digests = set(digest_by_path.values())
    violations = [
        violation(None, commit, f"recorded e2e-sha256 {value} matches no file this commit changed")
        for value in digests
        if value not in matched_digests
    ]
    return recorded_files, violations


def read_commit(repo, sha):
    return {
        "sha": sha,
        "subject": git(repo, "log", "-1", "--format=%s", sha).decode().strip(),
        "message": git(repo, "log", "-1", "--format=%B", sha).decode(),
        "changes": read_changes(repo, sha),
    }


def check_range(repo, commit_range):
    frozen = set()
    violations = []
    unfreeze_commits = []
    for sha in list_commits(repo, commit_range):
        commit = read_commit(repo, sha)
        if is_unfreeze(commit["subject"]):
            unfreeze_commits.append({"commit": sha, "subject": commit["subject"]})
        recorded_files, digest_violations = match_recorded_digests(repo, commit)
        violations += check_frozen_changes(commit, frozen, recorded_files)
        violations += digest_violations
        deleted = {path for status, path in commit["changes"] if status == DELETED_STATUS}
        frozen = (frozen - deleted) | recorded_files
    return {"violations": violations, "unfreeze_commits": unfreeze_commits}


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    options = parse_args(args)
    if options is None:
        print("Expected one <base>..<head> range and an optional --repo DIR. See --help.", file=sys.stderr)
        return 2
    if not Path(options["repo"]).is_dir():
        print(f"--repo {options['repo']} is not a directory", file=sys.stderr)
        return 1
    try:
        report = check_range(options["repo"], options["range"])
    except CheckFailure as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 1 if report["violations"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
