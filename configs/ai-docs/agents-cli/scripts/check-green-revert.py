#!/usr/bin/env python3
"""check-green-revert.py - prove a GREEN commit is what makes its
tests pass, and that without it they fail on an assertion.

A RED log shows the tests failed once. It cannot show the GREEN
commit is the change that fixed them. This script runs the test
command twice in a throwaway checkout of the GREEN commit: once
as committed, once with the GREEN commit reverted.
"""

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

PASS = "PASS"
FAIL = "FAIL"
EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2

# The commit-evidence hook owns the runner table that decides
# whether a failing run is an assertion failure, so a RED log
# and this check judge output by the same rules.
COMMIT_EVIDENCE_HOOK = Path(__file__).resolve().parent.parent / "hooks" / "check-tdd-coder-commit-evidence.py"


def print_help():
    print("""check-green-revert.py - prove a GREEN commit makes its RED tests pass

Usage:
  check-green-revert.py --repo <path> --red <sha> --green <sha> -- '<test command>'

  --repo   the git repo holding both commits
  --red    the RED commit: tests plus stubs; must be in --green's history
  --green  the GREEN commit: the implementation
  the test command is the one the RED log recorded; it runs under
  `bash -c` from the checkout's root

The command runs in a temporary git worktree under $TMPDIR, never
in the repo's own working tree, which is removed on every exit:
  1. at the GREEN commit, where it must exit 0
  2. with the GREEN commit reverted, where it must exit non-zero
     with an assertion failure the commit-evidence hook accepts

stdout: one JSON line {red_commit, green_commit, reverted_exit,
        reverted_is_intent_failure, green_exit, verdict}
stderr: why the verdict is FAIL
exit:   0 on PASS, 1 on FAIL, 2 on bad usage. A missing commit, a
        command that cannot run, or output from a runner the hook
        does not read is FAIL, never a skip.""")


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="check-green-revert.py", add_help=False)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--red", required=True)
    parser.add_argument("--green", required=True)
    parser.add_argument("command")
    return parser.parse_args(argv)


def load_red_output_classifier() -> Callable[[str], str | None]:
    spec = importlib.util.spec_from_file_location("check_tdd_coder_commit_evidence", COMMIT_EVIDENCE_HOOK)
    assert spec is not None and spec.loader is not None, f"cannot load {COMMIT_EVIDENCE_HOOK}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.get_red_output_problem


def run_git(directory: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True, text=True, check=False)


def run_test_command(checkout: Path, command: str) -> tuple[int, str]:
    result = subprocess.run(
        ["bash", "-c", command],
        cwd=checkout,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        check=False,
    )
    return result.returncode, result.stdout


def get_history_problem(*, repo: Path, red: str, green: str) -> str | None:
    for name, sha in (("--red", red), ("--green", green)):
        if run_git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            return f"{name} {sha} names no commit in {repo}"
    if run_git(repo, "merge-base", "--is-ancestor", red, green).returncode != 0:
        return f"RED commit {red} must be in GREEN commit {green}'s history"
    return None


def get_checkout_runs(*, repo: Path, green: str, command: str) -> tuple[int, int, str]:
    """Return (green_exit, reverted_exit, reverted_output).

    Raises RuntimeError when the checkout or the revert fails.
    """
    scratch = Path(tempfile.mkdtemp(prefix="check-green-revert-"))
    checkout = scratch / "checkout"
    try:
        added = run_git(repo, "worktree", "add", "--detach", "--quiet", str(checkout), green)
        if added.returncode != 0:
            raise RuntimeError(f"cannot check out GREEN commit {green}: {added.stderr.strip()}")
        green_exit, _ = run_test_command(checkout, command)
        reverted = run_git(checkout, "revert", "--no-commit", green)
        if reverted.returncode != 0:
            raise RuntimeError(f"cannot revert GREEN commit {green}: {reverted.stderr.strip()}")
        reverted_exit, reverted_output = run_test_command(checkout, command)
        return green_exit, reverted_exit, reverted_output
    finally:
        # Deleting the directory first lets prune drop the
        # worktree's record even when the run above raised.
        shutil.rmtree(scratch, ignore_errors=True)
        run_git(repo, "worktree", "prune")


def get_failure_reason(*, green_exit: int, reverted_exit: int, output_problem: str | None) -> str | None:
    if green_exit != 0:
        return f"the tests must pass with GREEN applied; they exited {green_exit}"
    if reverted_exit == 0:
        return "the tests must fail with GREEN reverted; they exited 0, so GREEN is not what makes them pass"
    if output_problem is not None:
        return f"the run with GREEN reverted must fail on an assertion: {output_problem}"
    return None


def check_green_revert(arguments: argparse.Namespace) -> tuple[dict, str | None]:
    report = {
        "red_commit": arguments.red,
        "green_commit": arguments.green,
        "reverted_exit": None,
        "reverted_is_intent_failure": False,
        "green_exit": None,
        "verdict": FAIL,
    }
    history_problem = get_history_problem(repo=arguments.repo, red=arguments.red, green=arguments.green)
    if history_problem is not None:
        return report, history_problem
    try:
        green_exit, reverted_exit, reverted_output = get_checkout_runs(
            repo=arguments.repo, green=arguments.green, command=arguments.command
        )
    except RuntimeError as error:
        return report, str(error)

    output_problem = load_red_output_classifier()(reverted_output) if reverted_exit != 0 else None
    failure_reason = get_failure_reason(green_exit=green_exit, reverted_exit=reverted_exit, output_problem=output_problem)
    report.update(
        reverted_exit=reverted_exit,
        reverted_is_intent_failure=reverted_exit != 0 and output_problem is None,
        green_exit=green_exit,
        verdict=PASS if failure_reason is None else FAIL,
    )
    return report, failure_reason


def main(argv: list[str]) -> int:
    if argv == ["--help"]:
        print_help()
        return EXIT_PASS
    try:
        arguments = parse_arguments(argv)
    except SystemExit:
        return EXIT_USAGE
    report, failure_reason = check_green_revert(arguments)
    print(json.dumps(report))
    if failure_reason is not None:
        print(f"check-green-revert.py: FAIL: {failure_reason}", file=sys.stderr)
        return EXIT_FAIL
    return EXIT_PASS


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
