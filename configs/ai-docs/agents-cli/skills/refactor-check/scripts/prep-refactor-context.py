#!/usr/bin/env python3
import os
import subprocess
import sys

FAILURE_EXIT = 1
OUTPUT_NAMES = ("diff", "changed-files.txt", "untracked-files.txt", "commit-messages.txt")
USAGE = "usage: prep-refactor-context.py [--base-ref <ref>] <work_dir> [<path>...]"


class PrepFailure(Exception):
    """Stops the run with exit_code; message, when set, goes
    to stderr first."""

    def __init__(self, exit_code, message=None):
        super().__init__(message)
        self.exit_code = exit_code
        self.message = message


def print_help():
    print("""prep-refactor-context.py - assemble /refactor-check's on-disk
context: unpushed commits, staged + unstaged changes, and
untracked files, scoped to optional path arguments.

Usage:
  prep-refactor-context.py [--base-ref <ref>] <work_dir>
    [<path>...]

--base-ref <ref> diffs from <ref>, ahead of the upstream and
  of resolve-base-ref.py.

stdin: none
stdout: one "<name>: <path>" line per file written into
  <work_dir>

exit: 0 on success, 1 on bad input, an unresolvable base
  ref, or an empty scope (nothing changed, nothing untracked)""")


def main(args):
    if args[:1] in (["-h"], ["--help"]):
        print_help()
        return 0
    try:
        explicit_base, work_dir, pathspecs = parse_arguments(args)
        write_context(explicit_base, work_dir, pathspecs)
    except PrepFailure as failure:
        if failure.message:
            print(failure.message, file=sys.stderr)
        return failure.exit_code
    for name in OUTPUT_NAMES:
        sys.stdout.buffer.write(os.fsencode(f"{name}: {work_dir}/{name}\n"))
    return 0


def parse_arguments(args):
    """The explicit base ref or "", the work dir, and the
    pathspecs that scope every output."""
    explicit_base = ""
    if args[:1] == ["--base-ref"]:
        if len(args) < 2 or not args[1]:
            raise PrepFailure(FAILURE_EXIT, "prep-refactor-context: --base-ref needs a <ref> value")
        explicit_base = args[1]
        args = args[2:]
    if not args:
        raise PrepFailure(FAILURE_EXIT, USAGE)
    return explicit_base, args[0], args[1:]


def write_context(explicit_base, work_dir, pathspecs):
    if not succeeds(["git", "rev-parse", "--show-toplevel"]):
        raise PrepFailure(FAILURE_EXIT, "prep-refactor-context: not inside a git repository")
    base = explicit_base or find_default_base_ref()

    # The merge-base, not base itself: a base that advanced past
    # this branch would show its newer commits reversed.
    merge_base = read_git_output(["merge-base", base, "HEAD"])

    # The caller owns work_dir's lifecycle; this only creates a
    # not-yet-created path, never removes anything.
    create_directory(work_dir)
    scope = ["--", *pathspecs]
    write_git_output(["diff", "-U20", merge_base, *scope], f"{work_dir}/diff")
    untracked = write_git_output(
        ["ls-files", "--others", "--exclude-standard", *scope], f"{work_dir}/untracked-files.txt"
    )
    tracked_changed = read_git_output(["diff", "--name-only", merge_base, *scope], strip=False)
    changed = sorted(set(split_lines(tracked_changed) + split_lines(untracked)))
    write_bytes(f"{work_dir}/changed-files.txt", b"".join(line + b"\n" for line in changed))
    write_git_output(["log", f"{merge_base}..HEAD", "--format=%B%n---%n", *scope], f"{work_dir}/commit-messages.txt")
    if not changed:
        raise PrepFailure(
            FAILURE_EXIT,
            "prep-refactor-context: nothing to refactor -- no changed or untracked files in the given scope",
        )


def find_default_base_ref():
    """The upstream when the branch tracks one, else the repo
    default branch: all a fresh /implement branch has, since
    its tail runs before the first push."""
    upstream = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if upstream.returncode == 0:
        return os.fsdecode(upstream.stdout.rstrip(b"\n"))
    resolver = os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts", "resolve-base-ref.py")
    try:
        resolved = subprocess.run([resolver], stdout=subprocess.PIPE, check=False)
    except OSError:
        resolved = None
    if resolved is None or resolved.returncode != 0:
        raise PrepFailure(
            FAILURE_EXIT,
            "prep-refactor-context: could not resolve a base ref"
            " (no upstream, no origin/HEAD, no local main or master)",
        )
    return os.fsdecode(resolved.stdout.rstrip(b"\n"))


def succeeds(command):
    completed = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return completed.returncode == 0


def read_git_output(git_args, strip=True):
    """git's stdout, its stderr passed through; a failing git
    stops the run with git's own exit status."""
    completed = subprocess.run(["git", *git_args], stdout=subprocess.PIPE, check=False)
    if completed.returncode != 0:
        raise PrepFailure(completed.returncode)
    output = completed.stdout
    return os.fsdecode(output.rstrip(b"\n")) if strip else output


def write_git_output(git_args, path):
    """Write git's stdout to path and return it as bytes."""
    output = read_git_output(git_args, strip=False)
    write_bytes(path, output)
    return output


def write_bytes(path, data):
    with open(path, "wb") as stream:
        stream.write(data)


def create_directory(path):
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as error:
        raise PrepFailure(FAILURE_EXIT, f"mkdir: {path}: {error.strerror}") from error


def split_lines(data):
    lines = data.split(b"\n")
    return lines[:-1] if data.endswith(b"\n") else lines if data else []


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
