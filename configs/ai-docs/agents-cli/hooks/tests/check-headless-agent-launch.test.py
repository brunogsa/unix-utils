"""Tests for the PreToolUse Bash guard that refuses a headless
Claude Code or Codex launch able to run commands outside the OS
sandbox.

A PreToolUse hook sees only the Bash command text, so a headless
agent's own child processes are confined only by the OS sandbox:
https://code.claude.com/docs/en/sandboxing
The sandbox escape hatch allowUnsandboxedCommands defaults
to true, so strict mode must be set explicitly:
https://code.claude.com/docs/en/settings-reference

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import io
import json
import shlex
import sys
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[2]
GUARD = HARNESS / "hooks" / "check-headless-agent-launch.py"
SHIPPED_STRICT_SETTINGS = HARNESS / "sandbox" / "headless-strict.settings.json"
SHIPPED_STRICT_SETTINGS_NAME = "configs/ai-docs/agents-cli/sandbox/headless-strict.settings.json"


@pytest.fixture
def guard(monkeypatch):
    monkeypatch.syspath_prepend(str(GUARD.parent))
    spec = importlib.util.spec_from_file_location("hooks.check-headless-agent-launch", GUARD)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def project(tmp_path):
    directory = tmp_path / "project"
    directory.mkdir()
    return directory


@pytest.fixture
def run_guard(guard, monkeypatch, capsys, project):
    """Return the hook's PreToolUse answer for a Bash
    command run from the project directory, or None when
    it lets the call run."""

    def answer_for(command):
        payload = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "cwd": str(project),
        }
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        exit_code = guard.main()
        output = capsys.readouterr()
        assert exit_code == 0, output.err
        if output.out:
            return json.loads(output.out)["hookSpecificOutput"]
        return None

    return answer_for


def strict_settings():
    return {
        "sandbox": {
            "enabled": True,
            "allowUnsandboxedCommands": False,
            "failIfUnavailable": True,
        },
        "permissions": {"defaultMode": "default"},
    }


def write_settings(directory, settings, name="strict.settings.json"):
    path = directory / name
    path.write_text(json.dumps(settings), encoding="utf-8")
    return path


def without(settings, section, key):
    del settings[section][key]
    return settings


def with_value(settings, section, key, value):
    settings[section][key] = value
    return settings


def decision_of(answer):
    return answer["permissionDecision"] if answer else None


BYPASS_FLAGS = [
    "--dangerously-skip-permissions",
    "--allow-dangerously-skip-permissions",
    "--permission-mode bypassPermissions",
    "--permission-mode=bypassPermissions",
]


class TestHeadlessClaudeLaunch:
    @pytest.mark.parametrize("print_flag", ["-p", "--print"])
    @pytest.mark.parametrize("bypass_flag", BYPASS_FLAGS)
    def test_denies_a_permission_bypass_even_with_strict_sandbox_settings(
        self, run_guard, project, print_flag, bypass_flag
    ):
        settings = write_settings(project, strict_settings())

        answer = run_guard(f"claude {print_flag} {bypass_flag} --settings {settings} 'summarize the diff'")

        assert decision_of(answer) == "deny"

    @pytest.mark.parametrize("print_flag", ["-p", "--print"])
    def test_denies_a_launch_without_settings_since_it_inherits_the_global_bypass_default(
        self, run_guard, print_flag
    ):
        assert decision_of(run_guard(f"claude {print_flag} 'summarize the diff'")) == "deny"

    @pytest.mark.parametrize(
        "settings",
        [
            without(strict_settings(), "sandbox", "enabled"),
            with_value(strict_settings(), "sandbox", "enabled", False),
            with_value(strict_settings(), "sandbox", "enabled", "true"),
            without(strict_settings(), "sandbox", "allowUnsandboxedCommands"),
            with_value(strict_settings(), "sandbox", "allowUnsandboxedCommands", True),
            without(strict_settings(), "sandbox", "failIfUnavailable"),
            with_value(strict_settings(), "sandbox", "failIfUnavailable", False),
            without(strict_settings(), "permissions", "defaultMode"),
            with_value(strict_settings(), "permissions", "defaultMode", "bypassPermissions"),
        ],
        ids=[
            "sandbox-not-enabled",
            "sandbox-disabled",
            "sandbox-enabled-as-a-string-not-a-boolean",
            "unsandboxed-retry-left-at-its-default",
            "unsandboxed-retry-allowed",
            "missing-sandbox-left-at-its-default",
            "missing-sandbox-tolerated",
            "permission-mode-inherited-from-global-settings",
            "permission-mode-bypass",
        ],
    )
    def test_denies_a_settings_file_that_leaves_a_sandbox_escape_open(self, run_guard, project, settings):
        path = write_settings(project, settings)

        assert decision_of(run_guard(f"claude -p --settings {path} 'summarize the diff'")) == "deny"

    def test_denies_settings_without_a_sandbox_section(self, run_guard, project):
        path = write_settings(project, {"permissions": {"defaultMode": "default"}})

        assert decision_of(run_guard(f"claude -p --settings {path} 'summarize the diff'")) == "deny"

    def test_denies_inline_settings_that_leave_the_unsandboxed_retry_allowed(self, run_guard):
        inline = json.dumps(with_value(strict_settings(), "sandbox", "allowUnsandboxedCommands", True))

        assert decision_of(run_guard(f"claude -p --settings {shlex.quote(inline)} 'summarize the diff'")) == "deny"

    def test_denies_a_settings_path_that_does_not_exist(self, run_guard, project):
        missing = project / "absent.settings.json"

        assert decision_of(run_guard(f"claude -p --settings {missing} 'summarize the diff'")) == "deny"

    def test_denies_a_settings_file_the_hook_cannot_read(self, run_guard, project):
        path = write_settings(project, strict_settings())
        path.chmod(0)
        try:
            answer = run_guard(f"claude -p --settings {path} 'summarize the diff'")
        finally:
            path.chmod(0o600)

        assert decision_of(answer) == "deny"

    def test_denies_a_settings_file_holding_invalid_json(self, run_guard, project):
        path = project / "broken.settings.json"
        path.write_text('{"sandbox": {"enabled": true,', encoding="utf-8")

        assert decision_of(run_guard(f"claude -p --settings {path} 'summarize the diff'")) == "deny"

    def test_denies_inline_settings_holding_invalid_json(self, run_guard):
        assert decision_of(run_guard("claude -p --settings '{\"sandbox\": ' 'summarize the diff'")) == "deny"

    def test_denies_a_settings_flag_given_no_value(self, run_guard):
        assert decision_of(run_guard("claude -p 'summarize the diff' --settings")) == "deny"

    def test_allows_strict_settings_given_as_a_file_path(self, run_guard, project):
        path = write_settings(project, strict_settings())

        assert decision_of(run_guard(f"claude -p --settings {path} 'summarize the diff'")) is None

    def test_allows_strict_settings_given_in_the_equals_form(self, run_guard, project):
        path = write_settings(project, strict_settings())

        assert decision_of(run_guard(f"claude -p --settings={path} 'summarize the diff'")) is None

    def test_allows_strict_settings_given_as_inline_json(self, run_guard):
        inline = json.dumps(strict_settings())

        assert decision_of(run_guard(f"claude -p --settings {shlex.quote(inline)} 'summarize the diff'")) is None

    def test_reads_a_relative_settings_path_from_the_hook_working_directory(self, run_guard, project):
        (project / "config").mkdir()
        write_settings(project / "config", with_value(strict_settings(), "sandbox", "enabled", False))

        answer = run_guard("claude -p --settings config/strict.settings.json 'summarize the diff'")

        assert decision_of(answer) == "deny"

    def test_allows_a_strict_relative_settings_path_from_the_hook_working_directory(self, run_guard, project):
        (project / "config").mkdir()
        write_settings(project / "config", strict_settings())

        answer = run_guard("claude -p --settings config/strict.settings.json 'summarize the diff'")

        assert decision_of(answer) is None

    def test_expands_a_home_relative_settings_path(self, run_guard, monkeypatch, tmp_path):
        home = tmp_path / "home"
        home.mkdir()
        monkeypatch.setenv("HOME", str(home))
        write_settings(home, with_value(strict_settings(), "sandbox", "failIfUnavailable", False))

        answer = run_guard("claude -p --settings ~/strict.settings.json 'summarize the diff'")

        assert decision_of(answer) == "deny"

    def test_allows_a_strict_home_relative_settings_path(self, run_guard, monkeypatch, tmp_path):
        home = tmp_path / "home"
        home.mkdir()
        monkeypatch.setenv("HOME", str(home))
        write_settings(home, strict_settings())

        answer = run_guard("claude -p --settings ~/strict.settings.json 'summarize the diff'")

        assert decision_of(answer) is None

    @pytest.mark.parametrize("permission_mode", ["--permission-mode default", "--permission-mode=plan"])
    def test_allows_settings_without_a_permission_mode_when_the_command_sets_a_non_bypass_one(
        self, run_guard, project, permission_mode
    ):
        path = write_settings(project, without(strict_settings(), "permissions", "defaultMode"))

        answer = run_guard(f"claude -p {permission_mode} --settings {path} 'summarize the diff'")

        assert decision_of(answer) is None

    def test_allows_a_bypass_settings_mode_overridden_by_a_non_bypass_command_mode(self, run_guard, project):
        settings = with_value(strict_settings(), "permissions", "defaultMode", "bypassPermissions")
        path = write_settings(project, settings)

        answer = run_guard(f"claude -p --permission-mode acceptEdits --settings {path} 'summarize the diff'")

        assert decision_of(answer) is None

    def test_accepts_the_shipped_strict_settings_file(self, run_guard):
        answer = run_guard(f"claude -p --settings {SHIPPED_STRICT_SETTINGS} 'summarize the diff'")

        assert decision_of(answer) is None


class TestWrappedLaunch:
    @pytest.mark.parametrize(
        "command",
        [
            "env FOO=1 timeout 600 claude -p --dangerously-skip-permissions 'summarize the diff'",
            "nohup claude --print --dangerously-skip-permissions 'summarize the diff'",
            "cd /srv/checkout && claude -p --dangerously-skip-permissions 'summarize the diff'",
            "claude -p --dangerously-skip-permissions 'summarize the diff' | tee run.log",
            "/usr/local/bin/claude -p --dangerously-skip-permissions 'summarize the diff'",
        ],
        ids=["env-and-timeout", "nohup", "after-cd-chain", "piped-to-tee", "absolute-path"],
    )
    def test_denies_a_bypass_launch_behind_a_wrapper_or_chain(self, run_guard, command):
        assert decision_of(run_guard(command)) == "deny"

    def test_denies_a_launch_without_settings_behind_env_and_timeout(self, run_guard):
        assert decision_of(run_guard("env FOO=1 timeout 600 claude -p 'summarize the diff'")) == "deny"


class TestCodexExec:
    @pytest.mark.parametrize("subcommand", ["exec", "e"])
    @pytest.mark.parametrize(
        "escape",
        [
            "--dangerously-bypass-approvals-and-sandbox",
            "--yolo",
            "--sandbox danger-full-access",
            "-s danger-full-access",
            "-c sandbox_mode=danger-full-access",
            "--config sandbox_mode=\"danger-full-access\"",
            "--config 'sandbox_mode=\"danger-full-access\"'",
        ],
    )
    def test_denies_a_headless_run_that_drops_the_sandbox(self, run_guard, subcommand, escape):
        assert decision_of(run_guard(f"codex {subcommand} {escape} 'summarize the diff'")) == "deny"

    @pytest.mark.parametrize(
        "command",
        [
            "codex exec 'summarize the diff'",
            "codex exec --sandbox workspace-write 'summarize the diff'",
        ],
    )
    def test_allows_a_headless_run_inside_the_sandbox(self, run_guard, command):
        assert decision_of(run_guard(command)) is None


class TestNonLaunchCommands:
    @pytest.mark.parametrize(
        "command",
        [
            "claude --version",
            "claude",
            "claude --dangerously-skip-permissions",
            "grep -n \"claude -p\" docs/headless.md",
            "echo 'claude -p --dangerously-skip-permissions'",
            "git commit -m 'claude -p'",
        ],
        ids=[
            "version-query",
            "interactive-session",
            "interactive-session-with-bypass",
            "search-for-the-launch-text",
            "echo-of-the-launch-text",
            "commit-message-naming-the-launch",
        ],
    )
    def test_allows_a_command_that_starts_no_headless_agent(self, run_guard, command):
        assert decision_of(run_guard(command)) is None


class TestDenyReason:
    @pytest.mark.parametrize(
        "command",
        [
            "claude -p --dangerously-skip-permissions 'summarize the diff'",
            "claude -p 'summarize the diff'",
        ],
        ids=["bypass-flag", "no-settings"],
    )
    def test_names_the_shipped_strict_settings_file(self, run_guard, command):
        answer = run_guard(command)

        assert answer is not None
        assert SHIPPED_STRICT_SETTINGS_NAME in answer["permissionDecisionReason"]

    @pytest.mark.parametrize(
        "command",
        [
            "claude -p --dangerously-skip-permissions 'summarize the diff'",
            "claude -p 'summarize the diff'",
        ],
        ids=["bypass-flag", "no-settings"],
    )
    def test_says_a_headless_run_needs_the_strict_os_sandbox(self, run_guard, command):
        answer = run_guard(command)

        assert answer is not None
        reason = answer["permissionDecisionReason"].replace(SHIPPED_STRICT_SETTINGS_NAME, "").casefold()
        assert "headless" in reason
        assert "sandbox" in reason
