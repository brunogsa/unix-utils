"""Tests for check-file-removal-recoverability.py, the
PreToolUse guard that blocks `rm` of a file with no recoverable
copy.

Each test feeds the guard a fake Bash payload on stdin, the way
Claude Code and Codex do, and reads the verdict from the exit
code: 0 lets the call run, 2 blocks it. No test runs the rm.

Usage:
  ./run-tests.py <this file>
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

HOOKS_DIR = Path(__file__).resolve().parent.parent
GUARD = HOOKS_DIR / "check-file-removal-recoverability.py"
SHIM = HOOKS_DIR / "check-file-removal-recoverability.sh"
LEGACY_ALIAS = HOOKS_DIR / "claude-rm-guard.sh"
ALLOWED = 0
BLOCKED = 2


def private_env(home):
    return with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8"})


def bash_payload(command, cwd, *, codex=False):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    if codex:
        payload["turn_id"] = "019a3f2e-turn-7"
    return json.dumps(payload)


def run_raw(stdin, cwd, home, argv=None):
    return subprocess.run(
        argv or [sys.executable, str(GUARD)],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(cwd),
        env=private_env(home),
    )


def git(repo, *args):
    subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True, text=True)


def init_repo(repo):
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "ana.souza@example.com")
    git(repo, "config", "user.name", "Ana Souza")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def track(repo, *paths):
    git(repo, "add", "--", *paths)
    git(repo, "commit", "-q", "-m", "fixture")


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "home"
    path.mkdir()
    return path


@pytest.fixture
def sandbox(tmp_path):
    """One repo with a tracked source file, an ignored build log
    and an untracked draft: the draft has exactly one copy."""
    repo = tmp_path / "sandbox"
    init_repo(repo)
    write(repo / "src" / "index.ts", "export const total = 1058.33;\n")
    write(repo / ".gitignore", "*.log\nnode_modules/\n")
    track(repo, "src/index.ts", ".gitignore")
    write(repo / "untracked.md", "draft notes, never committed\n")
    write(repo / "build.log", "webpack 5.91.0 compiled in 4213 ms\n")
    write(repo / "node_modules" / "left-pad" / "index.js", "module.exports = 1;\n")
    return repo


@pytest.fixture
def guard(sandbox, home):
    def run(command, cwd=None, **kwargs):
        where = cwd or sandbox
        return run_raw(bash_payload(command, where, **kwargs), where, home)

    return run


@pytest.fixture
def cross(tmp_path):
    """Repo A as the session cwd, repo B and a no-repo dir
    beside it, and symlinks tracked in repo A that lead into the
    others."""
    repo_a, repo_b, no_repo = tmp_path / "repo-a", tmp_path / "repo-b", tmp_path / "no-repo"
    init_repo(repo_a)
    init_repo(repo_b)
    write(repo_a / "README.md", "a readme\n")
    write(repo_a / "untracked-a.md", "draft in repo A\n")
    write(repo_b / ".gitignore", "*.log\n")
    write(repo_b / "calendar.anon-map.json", '{"alice": "user-1"}\n')
    write(repo_b / "build.log", "build output\n")
    write(repo_b / "untracked-b.md", "draft in repo B\n")
    write(repo_b / "clean-dir" / "kept.txt", "kept\n")
    write(repo_b / "mixed-dir" / "kept.txt", "kept\n")
    write(repo_b / "mixed-dir" / "new.txt", "only copy\n")
    write(no_repo / "notes.md", "only copy\n")
    write(no_repo / "drafts" / "idea.md", "only copy\n")
    track(repo_a, "README.md")
    track(repo_b, ".gitignore", "calendar.anon-map.json", "clean-dir/kept.txt", "mixed-dir/kept.txt")
    (repo_a / "linked-drafts").symlink_to(no_repo / "drafts")
    (repo_a / "into-b").symlink_to(repo_b / "clean-dir")
    (tmp_path / "alias-b").symlink_to(repo_b)
    write(repo_a / "victim.md", "tracked in repo A\n")
    write(repo_b / "victim.md", "only copy, in repo B\n")
    write(repo_a / "shadow.md", "only copy, in repo A\n")
    write(repo_b / "shadow.md", "tracked in repo B\n")
    track(repo_a, "linked-drafts", "into-b", "victim.md")
    track(repo_b, "shadow.md")
    return {"a": repo_a, "b": repo_b, "none": no_repo, "alias_b": tmp_path / "alias-b"}


class TestRecoverableTargets:
    @pytest.mark.parametrize("command", [
        "rm src/index.ts",
        "rm build.log",
        "rm -rf node_modules",
        "rm *.log",
        "rm -f missing-file.md",
        "rm -f *.tmp",
        "rm src/index.ts 2> errors.txt",
    ])
    def test_allows_rm_of_a_tracked_ignored_or_absent_path(self, guard, command):
        assert guard(command).returncode == ALLOWED

    def test_allows_rm_r_of_a_fully_tracked_directory(self, guard):
        assert guard("rm -r src").returncode == ALLOWED


class TestUnrecoverableTargets:
    @pytest.mark.parametrize("command", [
        "rm untracked.md",
        "rm -f untracked.md",
        "rm -rf untracked.md",
        "rm -f -- untracked.md",
        "/bin/rm untracked.md",
        "sudo rm untracked.md",
        "LC_ALL=C rm untracked.md",
        "rm *.md",
        "rm -r .",
    ])
    def test_blocks_rm_of_an_untracked_not_ignored_file(self, guard, command):
        assert guard(command).returncode == BLOCKED

    def test_names_the_untracked_target_and_the_trash_alternative_when_blocking(self, guard, sandbox):
        result = guard("rm untracked.md")

        assert f"untracked (non-ignored) file has no git copy: {sandbox / 'untracked.md'}" in result.stderr
        assert "use `trash` (trash-cli)" in result.stderr

    def test_blocks_rm_of_a_target_built_from_a_variable(self, guard):
        result = guard('rm "$DRAFT_PATH"')

        assert result.returncode == BLOCKED
        assert "unresolved variable/command-substitution" in result.stderr

    def test_blocks_rm_when_the_working_directory_is_no_git_repo(self, guard, cross):
        result = guard("rm notes.md", cwd=cross["none"])

        assert result.returncode == BLOCKED
        assert "not inside a git repo" in result.stderr

    def test_blocks_rm_after_a_bare_cd_into_a_home_that_is_no_git_repo(self, guard):
        assert guard("cd && rm notes.md").returncode == BLOCKED

    def test_blocks_rm_spelled_with_empty_quotes_inside_the_word(self, guard):
        assert guard("r''m untracked.md").returncode == BLOCKED


class TestFindDeleteHasNoTargetListToCheckForRecoverableCopy:
    @pytest.mark.parametrize("command", [
        "find . -name x -delete",
        "find . -name '*.log' -delete",
        "/usr/bin/find src -type f -delete",
        "sudo find . -empty -delete",
        "git status && find . -name build.log -delete",
    ])
    def test_blocks_find_with_the_delete_action_even_over_tracked_or_ignored_files(self, guard, command):
        assert guard(command).returncode == BLOCKED

    def test_names_find_delete_and_the_rm_way_out_when_blocking(self, guard):
        result = guard("find . -name '*.log' -delete")

        assert "find -delete" in result.stderr
        assert "use rm on the named paths" in result.stderr

    @pytest.mark.parametrize("command", [
        "find . -name delete",
        "find . -name '*.log' -print",
        "find . -path ./delete-me -prune",
    ])
    def test_allows_find_that_only_names_the_word_delete_without_the_delete_action(self, guard, command):
        assert guard(command).returncode == ALLOWED


class TestRemovalRunByFindOrXargsHasNoTargetListToCheck:
    @pytest.mark.parametrize("command", [
        "find . -name '*.log' -exec rm {} +",
        "find . -name build.log -execdir rm {} \\;",
        "find . -name '*.log' -ok rm {} \\;",
        "find . -name '*.log' -okdir rm {} \\;",
        "find . -name build.log -exec unlink {} \\;",
        "find . -type d -empty -exec rmdir {} +",
        "find . -name build.log -exec shred -u {} \\;",
        "find . -name '*.log' -exec /bin/rm {} +",
    ])
    def test_blocks_find_running_a_removal_command_on_each_match_even_over_ignored_files(self, guard, command):
        assert guard(command).returncode == BLOCKED

    def test_names_find_exec_rm_and_the_rm_way_out_when_blocking(self, guard):
        result = guard("find . -name '*.log' -exec rm {} +")

        assert "find -exec rm" in result.stderr
        assert "use rm on the named paths" in result.stderr

    @pytest.mark.parametrize("command", [
        "find . -name '*.log' | xargs rm",
        "find . -name '*.log' -print0 | xargs -0 rm",
        "find . -name '*.log' | xargs -I{} rm {}",
        "find . -name '*.log' | xargs sudo rm",
    ])
    def test_blocks_xargs_running_a_removal_command_on_its_input(self, guard, command):
        assert guard(command).returncode == BLOCKED

    @pytest.mark.parametrize("command", [
        "find . -name '*.log' | /usr/bin/xargs rm",
        "find . -name '*.log' | env xargs rm",
        "find . -name '*.log' | sudo xargs rm",
    ])
    def test_blocks_xargs_reached_by_path_or_through_a_wrapper_running_a_removal_command(self, guard, command):
        assert guard(command).returncode == BLOCKED

    @pytest.mark.parametrize("command", [
        "find . -name '*.log' -exec sh -c 'rm \"$1\"' _ {} \\;",
        "find . -name '*.log' -execdir /bin/bash -c 'unlink \"$1\"' _ {} \\;",
        "find . -name '*.log' | xargs sh -c 'rm -f \"$@\"' _",
        "find . -name '*.log' | xargs zsh -c 'shred -u \"$@\"' _",
        "find . -type d -empty | xargs /bin/dash -c 'rmdir \"$@\"' _",
    ])
    def test_blocks_find_or_xargs_running_a_shell_script_that_removes_files(self, guard, command):
        assert guard(command).returncode == BLOCKED

    @pytest.mark.parametrize("command", [
        "find . -name '*.log' | xargs sh -c 'echo \"$@\"' _",
        "find . -name '*.log' -exec bash -c 'grep -l format \"$1\"' _ {} \\;",
    ])
    def test_allows_find_or_xargs_running_a_shell_script_that_removes_nothing(self, guard, command):
        assert guard(command).returncode == ALLOWED

    def test_names_xargs_rm_and_the_rm_way_out_when_blocking(self, guard):
        result = guard("find . -name '*.log' | xargs rm")

        assert "xargs rm" in result.stderr
        assert "use rm on the named paths" in result.stderr

    @pytest.mark.parametrize("command", [
        "find . -name x -exec echo {} +",
        "find . -exec grep -l foo {} +",
    ])
    def test_allows_find_running_a_command_that_removes_nothing(self, guard, command):
        assert guard(command).returncode == ALLOWED

    @pytest.mark.parametrize("command", [
        "find . -name '*.log' | xargs echo",
        "find . -name '*.log' | xargs grep foo",
    ])
    def test_allows_xargs_running_a_command_that_removes_nothing(self, guard, command):
        assert guard(command).returncode == ALLOWED


class TestInertMentionsOfRm:
    """Commands that only mention rm as data must run: each case
    below was a live false block of an earlier guard."""

    @pytest.mark.parametrize("command", [
        'grep -i "git-guard\\|rm-guard"',
        'grep -rn "rm -rf" configs/',
        'grep -rn "rm -rf; keep looking" configs/',
        'grep -E -n "rm -rf|delete now" configs/',
        "grep -rn 'rm ' .",
        'echo "use rm carefully"',
        "git rm --cached src/index.ts",
        "ls -la check-file-removal-recoverability.sh",
    ])
    def test_allows_a_command_that_only_quotes_or_names_rm(self, guard, command):
        assert guard(command).returncode == ALLOWED

    def test_allows_a_commit_heredoc_whose_body_mentions_rm_dash_f_in_prose(self, guard):
        command = (
            "git commit -m \"$(cat <<'EOF'\n"
            "fix(hook): guard against unrecoverable rm\n\n"
            "Historical bug: a background agent once ran rm -f on an untracked file and\n"
            "the file was gone for good. This commit fixes the root cause.\n"
            "EOF\n"
            ")\""
        )
        assert guard(command).returncode == ALLOWED

    def test_blocks_a_real_rm_after_a_command_that_only_quotes_the_word_rm(self, guard):
        assert guard('grep -rn "rm" . && rm untracked.md').returncode == BLOCKED

    def test_blocks_a_real_rm_in_a_later_pipeline_stage(self, guard):
        assert guard("ls | rm untracked.md").returncode == BLOCKED


class TestUnparseableCommands:
    def test_blocks_an_unterminated_double_quote_that_contains_rm(self, guard):
        result = guard('grep -rn "rm -rf configs/')

        assert result.returncode == BLOCKED
        assert "could not parse an rm command safely" in result.stderr

    def test_blocks_a_real_rm_whose_heredoc_opener_line_has_an_unbalanced_quote(self, guard):
        command = "rm -f \"$(cat <<'EOF'\n/some/untracked/file.md\nEOF\n)\""
        assert guard(command).returncode == BLOCKED

    def test_allows_an_rm_only_in_a_heredoc_body_beside_a_segment_that_fails_to_parse(self, guard):
        command = "cat <<'EOF' > /tmp/x\nrm stuff\nEOF\necho $'it\\'s'"
        assert guard(command).returncode == ALLOWED

    def test_allows_an_unterminated_quote_that_never_mentions_rm(self, guard):
        assert guard('echo "unbalanced').returncode == ALLOWED


class TestCrossRepoTargets:
    @pytest.mark.parametrize("target", [
        "{b}/calendar.anon-map.json",
        "{alias_b}/calendar.anon-map.json",
        "{b}/build.log",
    ])
    def test_allows_rm_of_a_file_another_repo_tracks_or_ignores(self, guard, cross, target):
        command = "rm " + target.format(**cross)
        assert guard(command, cwd=cross["a"]).returncode == ALLOWED

    def test_allows_rm_r_of_a_fully_tracked_directory_in_another_repo(self, guard, cross):
        assert guard(f"rm -r {cross['b']}/clean-dir", cwd=cross["a"]).returncode == ALLOWED

    @pytest.mark.parametrize("command", [
        "rm {b}/untracked-b.md",
        "rm {a}/untracked-a.md",
        "rm {none}/notes.md",
        "rm -r {none}/drafts",
        "rm -r {b}/mixed-dir",
    ])
    def test_blocks_rm_of_an_untracked_target_judged_by_the_repo_that_owns_it(self, guard, cross, command):
        assert guard(command.format(**cross), cwd=cross["a"]).returncode == BLOCKED


class TestSymlinkResolution:
    """rm follows a symlink only for a trailing slash or a later
    `..`, while the shell's cd folds `sym/..` lexically."""

    @pytest.mark.parametrize(("command", "expected"), [
        ("rm -rf linked-drafts/", BLOCKED),
        ("rm linked-drafts", ALLOWED),
        ("rm into-b/../victim.md", BLOCKED),
        ("rm into-b/../shadow.md", ALLOWED),
        ("cd into-b/.. && rm shadow.md", BLOCKED),
        ("cd into-b/.. && rm victim.md", ALLOWED),
    ])
    def test_judges_the_path_rm_really_removes(self, guard, cross, command, expected):
        assert guard(command, cwd=cross["a"]).returncode == expected


class TestPayloadShapes:
    def test_blocks_an_untracked_rm_sent_in_the_codex_payload_shape(self, guard):
        assert guard("rm untracked.md", codex=True).returncode == BLOCKED

    @pytest.mark.parametrize("stdin", [
        json.dumps({"tool_name": "Bash"}),
        json.dumps({"tool_name": "Bash", "tool_input": {}}),
        json.dumps({"tool_name": "Bash", "tool_input": {"command": ""}}),
        json.dumps({"tool_name": "Bash", "tool_input": {"command": ["rm", "untracked.md"]}}),
    ])
    def test_allows_a_payload_without_a_command_string(self, sandbox, home, stdin):
        assert run_raw(stdin, sandbox, home).returncode == ALLOWED

    @pytest.mark.parametrize("stdin", ["", "rm untracked.md", "[1, 2]"])
    def test_blocks_stdin_that_is_no_json_object(self, sandbox, home, stdin):
        result = run_raw(stdin, sandbox, home)

        assert result.returncode == BLOCKED
        assert "hook stdin is not a JSON object" in result.stderr


def test_prints_its_usage_without_reading_stdin_when_asked_for_help(sandbox, home):
    result = run_raw("", sandbox, home, argv=[sys.executable, str(GUARD), "--help"])

    assert result.returncode == ALLOWED
    assert "exit: 0 to allow, 2 to block" in result.stdout


class TestLegacyShellRegistrations:
    """Sessions started before the port still run the .sh names
    from their loaded settings, so both must reach the guard."""

    @pytest.mark.parametrize("entry", [SHIM, LEGACY_ALIAS])
    def test_blocks_an_untracked_rm_through_a_legacy_name(self, sandbox, home, entry):
        result = run_raw(bash_payload("rm untracked.md", sandbox), sandbox, home, argv=["bash", str(entry)])

        assert result.returncode == BLOCKED
        assert "untracked (non-ignored) file has no git copy" in result.stderr

    def test_allows_a_tracked_rm_through_the_shim(self, sandbox, home):
        result = run_raw(bash_payload("rm src/index.ts", sandbox), sandbox, home, argv=["bash", str(SHIM)])

        assert result.returncode == ALLOWED

    # Claude Code blocks only on exit 2, so a guard crash
    # (python exits 1) must still block the call.
    def test_blocks_keeping_the_error_when_the_python_guard_crashes(self, tmp_path, home):
        shim = tmp_path / SHIM.name
        shim.write_text(SHIM.read_text(encoding="utf-8"), encoding="utf-8")
        write(tmp_path / GUARD.name, "raise RuntimeError('shlex choked on a heredoc')\n")

        result = run_raw(bash_payload("rm untracked.md", tmp_path), tmp_path, home, argv=["bash", str(shim)])

        assert result.returncode == BLOCKED
        assert "shlex choked on a heredoc" in result.stderr
