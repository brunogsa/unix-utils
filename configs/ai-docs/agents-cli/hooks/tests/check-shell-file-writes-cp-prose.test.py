"""Blackbox tests for hooks/check-shell-file-writes.py: a `cp`
onto a markdown file versus a `cp` onto a code file.

A Write of a markdown file that breaks the format rules is
only reported, never blocked, so a `cp` onto a markdown file
must not be stricter than the tool the guard points to.

The fixture repo lives in a throwaway directory outside /tmp and
/private/tmp, because the guard allows every path under them.
Each case runs the guard in a private HOME.

Usage:
  ./run-tests.py <this file>
"""

import json
import os
import shutil
import subprocess
import tempfile
from collections import namedtuple
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

HOOKS_DIR = Path(__file__).resolve().parent.parent
GUARD = HOOKS_DIR / "check-shell-file-writes.py"
LAUNCHER = [shutil.which("python3") or "python3"]
GUARD_SCRATCH_ROOTS = ("/tmp/", "/private/tmp/")
SCRATCH_FREE_TEMP_ROOT = "/dev/shm"

Ran = namedtuple("Ran", ["code", "stderr"])


def git(repo, *args):
    return subprocess.run(
        ["git", "-c", "maintenance.auto=false", "-C", str(repo), *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=True,
    )


@pytest.fixture(scope="module")
def repo_template(tmp_path_factory):
    repo = tmp_path_factory.mktemp("cp-prose-repo")
    (repo / "src").mkdir()
    (repo / "docs").mkdir()
    git(repo, "init", "--template=", "-q", ".")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    (repo / "README.md").write_text("# Readme\n", encoding="utf-8")
    (repo / "src" / "settings.py").write_text("x = 1\n", encoding="utf-8")
    git(repo, "add", "README.md", "src/settings.py")
    git(repo, "commit", "-q", "-m", "init")
    return repo


class Sandbox:
    def __init__(self, base, scratch, repo_template):
        self.base = base
        self.scratch = scratch
        self.repo = base / "repo"
        shutil.copytree(repo_template, self.repo)

        # Scratch under /tmp, which a Bash write never guards,
        # holding text that breaks each format checker.
        (scratch / "review-guide.md").write_text(
            "### 1. Review guide\n- The prototype spans\n80 lines.\n- Copy it in.\n", encoding="utf-8"
        )
        (scratch / "settings.py").write_text(
            "# This comment line is deliberately far longer than the comment-format width cap"
            " so the checker has something concrete to report.\nx = 1\n",
            encoding="utf-8",
        )

    def run(self, command, guard=GUARD):
        """The guard cwd'd into the repo on the given command:
        exit 0 allows, exit 2 blocks."""
        env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(self.base), "LANG": "C.UTF-8"})
        result = subprocess.run(
            [*LAUNCHER, str(guard)],
            input=json.dumps({"tool_input": {"command": command}}),
            capture_output=True,
            text=True,
            cwd=self.repo,
            env=env,
            check=False,
        )
        return Ran(result.returncode, result.stderr)


def is_under_guard_scratch_roots(path):
    return f"{path.resolve()}/".startswith(GUARD_SCRATCH_ROOTS)


def make_scratch_free_base():
    default_root = Path(tempfile.gettempdir())
    root = SCRATCH_FREE_TEMP_ROOT if is_under_guard_scratch_roots(default_root) else str(default_root)
    try:
        return Path(tempfile.mkdtemp(dir=root, prefix="check-shell-file-writes-cp-prose-test.")).resolve()
    except OSError as error:
        pytest.skip(f"NOT PROVEN: the default temp dir {default_root} sits under the guard's /tmp scratch roots, "
                    f"which the guard allows, and {root} is not writable ({error})")


@pytest.fixture
def sandbox(repo_template):
    base = make_scratch_free_base()
    scratch = Path(tempfile.mkdtemp(dir="/tmp", prefix="check-shell-file-writes-cp-prose-scratch."))
    yield Sandbox(base, scratch, repo_template)
    shutil.rmtree(base, ignore_errors=True)
    shutil.rmtree(scratch, ignore_errors=True)


def test_should_allow_cp_copying_a_scratch_file_that_breaks_the_markdown_format_rules_onto_a_new_repo_markdown_file(
    sandbox,
):
    ran = sandbox.run(f"cp {sandbox.scratch}/review-guide.md docs/review-guide.md")
    assert ran.code == 0


def test_should_allow_cp_copying_a_source_named_by_a_shell_variable_onto_a_new_repo_markdown_file(sandbox):
    # The reported copy named its source through a variable.
    # Onto markdown no source check is owed, so a source the
    # guard cannot read is no reason to block.
    ran = sandbox.run("cp $SCRATCHPAD/review-guide.md docs/review-guide.md")
    assert ran.code == 0


def test_should_block_a_copy_run_through_a_local_script_named_cp_onto_a_repo_markdown_file(sandbox):
    ran = sandbox.run(f"./cp {sandbox.scratch}/review-guide.md docs/review-guide.md")
    assert ran.code == 2


def copy_hooks_with_every_lib_module_but_the_extension_list(base):
    copy_dir = base / "hooks-without-extension-list"
    shutil.copytree(HOOKS_DIR / "lib", copy_dir / "lib", ignore=shutil.ignore_patterns("__pycache__"))
    (copy_dir / "lib" / "prose_format_extensions.py").unlink()
    shutil.copy(GUARD, copy_dir / GUARD.name)
    return copy_dir


def test_should_block_cp_onto_a_repo_markdown_file_when_the_shared_extension_list_is_missing(sandbox):
    # With the list unreadable the guard cannot tell markdown
    # from code, so it fails closed on a cp onto markdown too.
    copy_dir = copy_hooks_with_every_lib_module_but_the_extension_list(sandbox.base)
    ran = sandbox.run(
        f"cp {sandbox.scratch}/review-guide.md docs/review-guide.md",
        guard=copy_dir / GUARD.name,
    )
    assert ran.code == 2


def test_should_allow_cp_copying_a_scratch_file_that_breaks_the_comment_format_rules_over_a_tracked_python_file(
    sandbox,
):
    ran = sandbox.run(f"cp {sandbox.scratch}/settings.py src/settings.py")
    assert ran.code == 0


def test_should_allow_cp_copying_a_scratch_python_file_that_breaks_the_comment_format_rules_into_a_target_directory_named_by_the_t_flag(
    sandbox,
):
    ran = sandbox.run(f"cp -t src {sandbox.scratch}/settings.py")
    assert ran.code == 0


def test_should_block_mv_moving_a_scratch_file_that_breaks_the_markdown_format_rules_onto_a_new_repo_markdown_file(
    sandbox,
):
    ran = sandbox.run(f"mv {sandbox.scratch}/review-guide.md docs/review-guide.md")
    assert ran.code == 2


def test_should_explain_the_format_check_when_a_markdown_move_is_blocked(sandbox):
    ran = sandbox.run(f"mv {sandbox.scratch}/review-guide.md docs/review-guide.md")
    assert "File copies require readable sources and may require Markdown format checks:" in ran.stderr


def test_should_block_mv_onto_a_repo_markdown_file_when_the_prose_checker_is_not_executable(sandbox):
    # An unexecutable checker must skip only that source's
    # check and report it, never crash the guard: a crash
    # exits 1, which Claude Code treats as non-blocking.
    alt = sandbox.base / "alt"
    shutil.copytree(HOOKS_DIR / "lib", alt / "hooks" / "lib", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(GUARD, alt / "hooks" / GUARD.name)
    (alt / "scripts").mkdir()
    checker = alt / "scripts" / "check-prose-file.py"
    shutil.copy(HOOKS_DIR.parent / "scripts" / "check-prose-file.py", checker)
    checker.chmod(0o644)
    ran = sandbox.run(
        f"mv {sandbox.scratch}/review-guide.md docs/review-guide.md",
        guard=alt / "hooks" / GUARD.name,
    )
    assert ran.code == 2
