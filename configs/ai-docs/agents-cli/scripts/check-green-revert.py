#!/usr/bin/env python3
"""check-green-revert.py - prove a GREEN commit is what makes
its tests pass, and that without it they fail on an assertion.

A RED log shows the tests failed once. It cannot show the GREEN
commit is the change that fixed them. This script runs the test
command twice in a throwaway checkout of the GREEN commit: once
as committed, once with the GREEN commit reverted.
"""

import argparse
import contextlib
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from quality_metrics.checked_trees import link_dependencies

PASS = "PASS"
FAIL = "FAIL"
EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
DEFAULT_TIMEOUT_SECONDS = 300
PATH_START_AT_WORD_OR_AFTER_SEPARATOR = r"(?<![^\s=:'\"<>;&|()])"
PATH_BODY = r"/[^\s'\"<>;&|()]*"
ABSOLUTE_PATH = re.compile(PATH_START_AT_WORD_OR_AFTER_SEPARATOR + PATH_BODY)

# The commit-evidence hook owns the runner table that decides
# whether a failing run is an assertion failure, so a RED log
# and this check judge output by the same rules.
COMMIT_EVIDENCE_HOOK = Path(__file__).resolve().parent.parent / "hooks" / "check-tdd-green-coder-commit-evidence.py"


def print_help():
    print("""check-green-revert.py - prove a GREEN commit makes its RED tests pass

Usage:
  check-green-revert.py --repo <path> --red <sha> --green <sha> [--timeout <seconds>] -- '<test command>'

  --repo     the git repo holding both commits
  --red      the RED commit: tests plus stubs; must be in --green's history
  --green    the GREEN commit: the implementation
  --timeout  seconds each test run may take, default 300; a run that
             outruns it is killed with its child processes and is FAIL
  the test command is the one the RED log recorded; it runs under
  `bash -c` from the checkout's root. A command naming an absolute
  path inside the real repo, such as `cd /path/to/repo && ...`, would
  run outside the worktree, so it is FAIL before anything runs

The command runs in a temporary git worktree under $TMPDIR, never
in the repo's own working tree, which is removed on every exit.
Each outermost node_modules of the repo's working tree is linked
into the checkout, so a runner installed there still runs:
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
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("command")
    return parser.parse_args(argv)


def load_red_output_classifier() -> Callable[[str], str | None]:
    spec = importlib.util.spec_from_file_location("check_tdd_green_coder_commit_evidence", COMMIT_EVIDENCE_HOOK)
    assert spec is not None and spec.loader is not None, f"cannot load {COMMIT_EVIDENCE_HOOK}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.get_red_output_problem


def run_git(directory: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True, text=True, check=False)


def kill_process_group_with_children(process: subprocess.Popen) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


def run_test_command(*, checkout: Path, command: str, timeout_seconds: float) -> tuple[int, str]:
    process = subprocess.Popen(
        ["bash", "-c", command],
        cwd=checkout,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        start_new_session=True,
    )
    try:
        output, _ = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        kill_process_group_with_children(process)
        process.communicate()
        raise RuntimeError(
            f"the test command timed out after {timeout_seconds:g} s; a timeout is a failure, never a pass"
        ) from None
    return process.returncode, output


def get_real_tree_problem(*, repo: Path, command: str) -> str | None:
    shown_root = Path(run_git(repo, "rev-parse", "--show-toplevel").stdout.strip())
    repo_roots = {shown_root, shown_root.resolve()}
    for path_text in ABSOLUTE_PATH.findall(command):
        path_forms = {Path(os.path.normpath(path_text)), Path(path_text).resolve()}
        if any(form.is_relative_to(root) for form in path_forms for root in repo_roots):
            return (
                f"the test command names {path_text}, inside the real repo {shown_root}, so it would run outside "
                "the throwaway worktree; name paths relative to the checkout root instead"
            )
    return None


def get_history_problem(*, repo: Path, red: str, green: str) -> str | None:
    for name, sha in (("--red", red), ("--green", green)):
        if run_git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            return f"{name} {sha} names no commit in {repo}"
    if run_git(repo, "merge-base", "--is-ancestor", red, green).returncode != 0:
        return f"RED commit {red} must be in GREEN commit {green}'s history"
    return None


def get_checkout_runs(*, repo: Path, green: str, command: str, timeout_seconds: float) -> tuple[int, int, str]:
    """Return (green_exit, reverted_exit, reverted_output).

    Raises RuntimeError when the checkout or the revert fails,
    or a test run times out.
    """
    scratch = Path(tempfile.mkdtemp(prefix="check-green-revert-"))
    checkout = scratch / "checkout"
    try:
        added = run_git(repo, "worktree", "add", "--detach", "--quiet", str(checkout), green)
        if added.returncode != 0:
            raise RuntimeError(f"cannot check out GREEN commit {green}: {added.stderr.strip()}")
        repo_root = Path(run_git(repo, "rev-parse", "--show-toplevel").stdout.strip())
        link_dependencies(repo=repo_root, tree=checkout)
        green_exit, _ = run_test_command(checkout=checkout, command=command, timeout_seconds=timeout_seconds)
        reverted = run_git(checkout, "revert", "--no-commit", green)
        if reverted.returncode != 0:
            raise RuntimeError(f"cannot revert GREEN commit {green}: {reverted.stderr.strip()}")
        reverted_exit, reverted_output = run_test_command(
            checkout=checkout, command=command, timeout_seconds=timeout_seconds
        )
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
    setup_problem = get_history_problem(
        repo=arguments.repo, red=arguments.red, green=arguments.green
    ) or get_real_tree_problem(repo=arguments.repo, command=arguments.command)
    if setup_problem is not None:
        return report, setup_problem
    try:
        green_exit, reverted_exit, reverted_output = get_checkout_runs(
            repo=arguments.repo, green=arguments.green, command=arguments.command, timeout_seconds=arguments.timeout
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
