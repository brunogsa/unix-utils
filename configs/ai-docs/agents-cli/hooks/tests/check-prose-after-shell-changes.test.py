"""Blackbox tests for hooks/check-prose-after-shell-changes.py.

Each case drives the hook the way Claude Code does: the
PreToolUse --mark step, then the Bash command itself, then the
PostToolUse step, all with one tool_use_id.

Every case gets its own fixture repo and a private HOME and
TMPDIR, and the TMPDIR also holds the markers, so no case sees
another's files.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import namedtuple
from functools import cache
from pathlib import Path
from unittest.mock import patch

import pytest
from child_process_env import with_coverage_collector_variables

HOOKS_DIR = Path(__file__).resolve().parent.parent
SCRIPT = HOOKS_DIR / "check-prose-after-shell-changes.py"
sys.path.insert(0, str(HOOKS_DIR.parent / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
LAUNCHER = [sys.executable]
SETTINGS = HOOKS_DIR.parent / "settings.json"
MARK_COMMAND = "python3 ~/.claude/hooks/check-prose-after-shell-changes.py --mark"
CHECK_COMMAND = "python3 ~/.claude/hooks/check-prose-after-shell-changes.py"

# One paragraph on two physical lines: a hard-wrap finding.
HARD_WRAPPED_PROSE = "This paragraph was typed by hand and\nhard-wrapped across two lines.\n"
NOT_OUR_FILE_LINE = (
    "A flagged file this command never wrote may be another session's: leave it to its owner, do not edit it."
)

Ran = namedtuple("Ran", ["code", "stdout", "stderr"])


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


@cache
def _repo_seed(tmp_root):
    repo = Path(tempfile.mkdtemp(prefix="prose-after-check-repo-", dir=tmp_root))
    (repo / "docs").mkdir()
    (repo / "build").mkdir()
    git(repo, "init", "-q", ".")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    (repo / "README.md").write_text("# Readme\n", encoding="utf-8")
    (repo / ".gitignore").write_text("build/\n", encoding="utf-8")
    git(repo, "add", "README.md", ".gitignore")
    git(repo, "-c", "maintenance.auto=false", "commit", "-q", "-m", "init")
    return repo


class Fixture:
    """A repo with one committed README.md, an ignored build/
    and an empty docs/, plus a scratch directory outside it
    holding a hard-wrapped a.md."""

    def __init__(self, base):
        self.base = base
        self.home = base / "home"
        self.tmpdir = base / "tmp"
        self.repo = base / "repo"
        self.scratch = base / "scratch"
        self.calls = 0
        for directory in (self.home, self.tmpdir, self.scratch):
            directory.mkdir(parents=True)
        shutil.copytree(_repo_seed(base.parent), self.repo, symlinks=True)
        (self.scratch / "a.md").write_text(HARD_WRAPPED_PROSE, encoding="utf-8")

    def marker(self, tool_use_id):
        return self.tmpdir / "claude-bash-prose-aftercheck" / tool_use_id

    def env(self, env_set=None):
        env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(self.home), "TMPDIR": str(self.tmpdir), "LANG": "C.UTF-8"})
        env.update(env_set or {})
        return env

    def run_hook(self, cwd, payload, *command, env_set=None):
        result = subprocess.run(
            [*LAUNCHER, *command],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            cwd=cwd,
            env=self.env(env_set),
            check=False,
        )
        return Ran(result.returncode, result.stdout, result.stderr)

    def mark(self, cwd, tool_use_id, script=SCRIPT):
        payload = {"tool_name": "Bash", "tool_use_id": tool_use_id}
        if script != SCRIPT:
            return self.run_hook(cwd, payload, script, "--mark")
        result = run_python_cli(script, "--mark", stdin=json.dumps(payload), cwd=cwd, env=self.env())
        return Ran(result.returncode, result.stdout, result.stderr)

    def aftercheck(self, cwd, tool_use_id, env_set=None, script=SCRIPT):
        payload = {"tool_name": "Bash", "tool_use_id": tool_use_id}
        if script != SCRIPT or env_set is not None:
            return self.run_hook(cwd, payload, script, env_set=env_set)

        checker = HOOKS_DIR.parent / "scripts" / "check-prose-file.py"
        real_run = subprocess.run

        def run_checker(command, **kwargs):
            is_checker_call = command[0] == str(checker) and kwargs == {"check": False}
            if not is_checker_call or not os.access(checker, os.X_OK):
                return real_run(command, **kwargs)
            result = run_python_cli(checker, *map(os.fsdecode, command[1:]))
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
            return result

        with patch.object(subprocess, "run", run_checker):
            result = run_python_cli(script, stdin=json.dumps(payload), cwd=cwd, env=self.env())
        return Ran(result.returncode, result.stdout, result.stderr)

    def run_command_with_hooks(self, cwd, command, script=SCRIPT):
        """Mark, run the command, then run the after-check, all
        in cwd under one tool_use_id."""
        self.calls += 1
        tool_use_id = f"toolu_01AfterCheck{self.calls}"
        self.mark(cwd, tool_use_id, script=script)

        # A later stamp needs a clock tick past the marker's.
        time.sleep(0.05)
        subprocess.run(
            ["bash", "-c", command],
            cwd=cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return self.aftercheck(cwd, tool_use_id, script=script)


@pytest.fixture
def fixture(tmp_path):
    return Fixture(tmp_path.resolve())


class TestReportsWhatABashCommandLanded:
    def test_should_report_a_markdown_file_copied_into_a_directory_the_same_command_created(self, fixture):
        ran = fixture.run_command_with_hooks(
            fixture.repo, f"mkdir docs/new && cp {fixture.scratch}/a.md docs/new"
        )
        assert ran.code == 2
        assert "a.md" in ran.stderr
        assert "hard-wrap" in ran.stderr

    def test_should_report_a_markdown_file_moved_in_inside_a_directory_the_same_command_created(self, fixture):
        # mv keeps a file's mtime, so only its ctime shows the
        # move: b.md is written before the marker.
        (fixture.scratch / "b.md").write_text(HARD_WRAPPED_PROSE, encoding="utf-8")
        ran = fixture.run_command_with_hooks(
            fixture.repo,
            f"mkdir {fixture.scratch}/d && mv {fixture.scratch}/b.md {fixture.scratch}/d/ && mv {fixture.scratch}/d docs/",
        )
        assert ran.code == 2
        assert "b.md" in ran.stderr
        assert "hard-wrap" in ran.stderr

    def test_should_report_a_markdown_file_written_from_a_heredoc(self, fixture):
        ran = fixture.run_command_with_hooks(
            fixture.repo, f"cat > docs/x.md <<'EOF'\n{HARD_WRAPPED_PROSE}EOF"
        )
        assert ran.code == 2
        assert "x.md" in ran.stderr
        assert "hard-wrap" in ran.stderr

    def test_should_warn_that_a_flagged_file_this_command_never_wrote_may_be_another_sessions(self, fixture):
        # A parallel session's write lands in the same report,
        # and the fix line alone would have the model edit it.
        ran = fixture.run_command_with_hooks(fixture.repo, f"cp {fixture.scratch}/a.md docs/x.md")
        assert NOT_OUR_FILE_LINE in ran.stderr

    def test_should_report_a_markdown_file_written_by_a_command_that_then_exits_non_zero(self, fixture):
        # A non-zero exit fires PostToolUseFailure, so a
        # trailing `false` must not hide a write.
        tool_use_id = "toolu_01AfterCheckFailed"
        fixture.mark(fixture.repo, tool_use_id)
        time.sleep(0.05)
        subprocess.run(
            ["bash", "-c", f"cp {fixture.scratch}/a.md docs/x.md; false"],
            cwd=fixture.repo,
            check=False,
        )
        payload = {
            "hook_event_name": "PostToolUseFailure",
            "tool_name": "Bash",
            "tool_input": {"command": "cp a.md docs/x.md; false"},
            "tool_use_id": tool_use_id,
            "error": "Exit code 1",
            "is_interrupt": False,
        }
        ran = fixture.run_hook(fixture.repo, payload, SCRIPT)
        assert ran.code == 2
        assert "x.md" in ran.stderr
        assert not fixture.marker(tool_use_id).exists()


class TestFindsTheProseChecker:
    def test_should_report_a_landed_markdown_file_when_the_hook_runs_through_a_symlink(self, fixture):
        linked_hooks = fixture.base / "linked-hooks"
        linked_hooks.mkdir()
        linked_hook = linked_hooks / SCRIPT.name
        linked_hook.symlink_to(SCRIPT)
        ran = fixture.run_command_with_hooks(fixture.repo, f"cp {fixture.scratch}/a.md docs/x.md", script=linked_hook)
        assert ran.code == 2
        assert "hard-wrap" in ran.stderr

    def test_should_block_and_name_the_checker_when_a_landed_file_cannot_be_checked(self, fixture):
        lone_hooks = fixture.base / "lone-hooks"
        lone_hooks.mkdir()
        lone_hook = lone_hooks / SCRIPT.name
        shutil.copy(SCRIPT, lone_hook)
        ran = fixture.run_command_with_hooks(fixture.repo, f"cp {fixture.scratch}/a.md docs/x.md", script=lone_hook)
        assert ran.code == 2
        assert "check-prose-file.py" in ran.stderr
        assert "x.md" in ran.stderr


class TestStaysSilentWhenNothingToCheckChanged:
    def test_should_stay_silent_when_the_command_changes_no_work_tree_file(self, fixture):
        ran = fixture.run_command_with_hooks(fixture.repo, f"printf 'done\\n' > {fixture.scratch}/out.txt")
        assert (ran.code, ran.stderr) == (0, "")

    def test_should_stay_silent_about_a_dirty_file_the_command_did_not_touch(self, fixture):
        (fixture.repo / "docs" / "old.md").write_text(HARD_WRAPPED_PROSE, encoding="utf-8")
        ran = fixture.run_command_with_hooks(fixture.repo, f"printf 'done\\n' > {fixture.scratch}/out.txt")
        assert (ran.code, ran.stderr) == (0, "")

    def test_should_stay_silent_when_no_marker_was_recorded_for_the_call(self, fixture):
        (fixture.repo / "docs" / "a.md").write_text(HARD_WRAPPED_PROSE, encoding="utf-8")
        ran = fixture.aftercheck(fixture.repo, "toolu_01NeverMarked")
        assert (ran.code, ran.stderr) == (0, "")

    def test_should_stay_silent_when_the_cwd_is_not_a_git_work_tree(self, fixture):
        plain_dir = fixture.base / "plain"
        plain_dir.mkdir()
        ran = fixture.run_command_with_hooks(plain_dir, f"cp {fixture.scratch}/a.md notes.md")
        assert (ran.code, ran.stderr) == (0, "")

    def test_should_stay_silent_when_the_changed_file_is_git_ignored(self, fixture):
        ran = fixture.run_command_with_hooks(fixture.repo, f"cp {fixture.scratch}/a.md build/a.md")
        assert (ran.code, ran.stderr) == (0, "")

    def test_should_stay_silent_when_git_is_not_installed(self, fixture):
        tool_use_id = "toolu_01NoGit"
        fixture.mark(fixture.repo, tool_use_id)
        time.sleep(0.05)
        (fixture.repo / "docs" / "x.md").write_text(HARD_WRAPPED_PROSE, encoding="utf-8")

        # A PATH with every tool but git, so only git differs.
        bin_dir = fixture.base / "bin-without-git"
        bin_dir.mkdir()
        for tool in ("cat", "dirname", "jq", "mkdir", "python3", "rm"):
            found = shutil.which(tool)
            if found:
                (bin_dir / tool).symlink_to(found)
        ran = fixture.aftercheck(fixture.repo, tool_use_id, env_set={"PATH": str(bin_dir)})
        assert (ran.code, ran.stderr) == (0, "")


class TestMarkerIds:
    def test_should_stamp_a_marker_named_by_the_tool_use_id(self, fixture):
        ran = fixture.mark(fixture.repo, "toolu_01Stamped")
        assert ran.code == 0
        assert fixture.marker("toolu_01Stamped").is_file()

    @pytest.mark.parametrize("tool_use_id", ["", "../escape", "nested/id", "with space"])
    def test_should_exit_0_and_write_no_marker_for_an_id_that_is_not_a_plain_name(self, fixture, tool_use_id):
        ran = fixture.mark(fixture.repo, tool_use_id)
        written = [path for path in fixture.tmpdir.rglob("*") if path.is_file()]
        assert (ran.code, written) == (0, [])


class TestRegistration:
    @staticmethod
    def commands_for(event):
        settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return [
            hook["command"]
            for entry in settings["hooks"].get(event, [])
            if entry.get("matcher") == "Bash"
            for hook in entry["hooks"]
        ]

    def test_should_mark_every_bash_call_before_it_runs(self):
        assert MARK_COMMAND in self.commands_for("PreToolUse")

    def test_should_run_the_after_check_once_every_bash_call_succeeds(self):
        assert self.commands_for("PostToolUse") == [CHECK_COMMAND]

    def test_should_run_the_after_check_once_every_bash_call_fails(self):
        assert self.commands_for("PostToolUseFailure") == [CHECK_COMMAND]
