"""lateral-session.py: open a tmux window running claude or
codex with a prompt file as its first message.

tmux, claude and codex are stubs: the tmux stub runs the new
window's command in a plain shell so the agent stub records the
arguments it would have received.
"""

import importlib.util
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from lateral_session_support import REFUSAL_PREFIX, refusal_lines, run_lateral as run_lateral_process

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SKILL_DIR = CHECKOUT_SCRIPTS.parent
LATERAL_SESSION = CHECKOUT_SCRIPTS / "lateral-session.py"

LAUNCH_COMMAND = '{tool} -- "Read the file at $LATERAL_PROMPT_FILE and follow its instructions."'

# On macOS a node-launched codex got SIGKILL before running
# when one argument passed about 2000 bytes, while 1000 bytes
# survived.
ARGUMENT_BYTES_KNOWN_TO_SURVIVE = 1000


def pointer_to(prompt_path):
    return f"Read the file at {prompt_path} and follow its instructions."


def run_lateral(*arguments, env, script=LATERAL_SESSION, timeout=30):
    return run_lateral_process(*arguments, env=env, script=script, timeout=timeout)


@pytest.fixture
def lateral_session():
    spec = importlib.util.spec_from_file_location("lateral-session", SCRIPTS / LATERAL_SESSION.name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(LATERAL_SESSION)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("tool_command", [("claude", "claude"), ("codex", "codex --no-daemon")])
def test_main_execs_tmux_in_the_requested_repo(lateral_session, env, repo_dir, prompt_file, tool_command):
    tool, command = tool_command
    arguments = ["--tool", tool, str(repo_dir), str(prompt_file)]
    with patch.dict(os.environ, env, clear=True), patch("os.execvp", side_effect=SystemExit(0)) as launch:
        with pytest.raises(SystemExit) as exit_status:
            lateral_session.main(arguments)

    assert exit_status.value.code == 0
    launch.assert_called_once_with("tmux", [
        "tmux", "new-window", "-c", str(repo_dir), "-e", f"LATERAL_PROMPT_FILE={prompt_file}",
        LAUNCH_COMMAND.format(tool=command),
    ])


def test_main_detects_codex_and_reports_missing_tmux(lateral_session, env, repo_dir, prompt_file, capsys):
    with patch.dict(os.environ, dict(env, CODEX_THREAD_ID="codex-parent"), clear=True):
        with patch("os.execvp", side_effect=FileNotFoundError) as launch:
            status = lateral_session.main([str(repo_dir), str(prompt_file)])

    assert status == 127
    launch.assert_called_once_with("tmux", [
        "tmux", "new-window", "-c", str(repo_dir), "-e", f"LATERAL_PROMPT_FILE={prompt_file}",
        LAUNCH_COMMAND.format(tool="codex --no-daemon"),
    ])
    assert capsys.readouterr().err == "lateral-session: tmux not found\n"


def test_main_refuses_outside_tmux_without_executing_a_window(lateral_session, outside_tmux_env, capsys):
    with patch.dict(os.environ, outside_tmux_env, clear=True), patch("os.execvp") as launch:
        assert lateral_session.main([]) == 2

    launch.assert_not_called()
    assert capsys.readouterr().err == f"{REFUSAL_PREFIX} - not inside tmux\n"


def test_main_refuses_unknown_tool_without_executing_a_window(lateral_session, env, capsys, repo_dir, prompt_file):
    arguments = ["--tool", "gemini", str(repo_dir), str(prompt_file)]
    with patch.dict(os.environ, env, clear=True), patch("os.execvp") as launch:
        assert lateral_session.main(arguments) == 2

    launch.assert_not_called()
    assert capsys.readouterr().err == f"{REFUSAL_PREFIX} - unknown tool: gemini\n"


def assert_refused(result, fakes):
    assert result.returncode == 2
    assert result.stdout == ""
    assert refusal_lines(result.stderr) != []
    assert fakes.tmux_calls() == []


class TestLaunch:
    def test_opens_one_unnamed_window_in_the_repo_running_claude_with_double_dash_then_a_pointer_to_the_prompt_file(
            self, env, fakes, repo_dir, prompt_file):
        result = run_lateral(str(repo_dir), str(prompt_file), env=dict(env, CLAUDE_CODE_ENTRYPOINT="cli"))

        assert result.returncode == 0
        assert result.stdout == ""
        assert fakes.tmux_calls() == [[
            "new-window", "-c", str(repo_dir), "-e", f"LATERAL_PROMPT_FILE={prompt_file}",
            LAUNCH_COMMAND.format(tool="claude"),
        ]]
        assert fakes.agent_start("claude") == {
            "cwd": str(repo_dir), "argv": ["--", pointer_to(prompt_file)],
        }

    def test_hands_a_30000_byte_prompt_full_of_shell_syntax_over_as_one_short_pointer_naming_its_path_verbatim(
            self, env, fakes, repo_dir, tmp_path):
        prompt_dir = tmp_path / "dir with a 'quote"
        prompt_dir.mkdir()
        prompt_path = prompt_dir / "prompt file's.txt"
        body = "- starts with a dash\n" "say \"hi\" and 'bye' $HOME $(date) `id`\n\n" "ação: preço R$ 10\n"
        while len(body) < 30000:
            body += "0123456789abcdefghij ação 0123456789 $X \"q\"\n"
        prompt_path.write_text(body + "\n\n", encoding="utf-8")

        result = run_lateral(str(repo_dir), str(prompt_path), env=env)

        assert result.returncode == 0
        assert result.stderr == ""
        assert prompt_path.stat().st_size >= 30000
        argv = fakes.agent_start("claude")["argv"]
        assert argv == ["--", f"Read the file at {tmp_path}/dir with a 'quote/prompt file's.txt and follow its instructions."]
        assert len(argv[1].encode()) < ARGUMENT_BYTES_KNOWN_TO_SURVIVE

    def test_inherits_codex_without_its_daemon_when_run_through_a_symlinked_skill_directory(
            self, env, fakes, repo_dir, prompt_file):
        linked_skill = repo_dir.parent / "lateral-skill"
        linked_skill.symlink_to(SKILL_DIR)

        result = run_lateral(str(repo_dir), str(prompt_file),
                             env=dict(env, CODEX_THREAD_ID="codex-parent"),
                             script=linked_skill / "scripts" / LATERAL_SESSION.name)

        assert result.returncode == 0
        assert fakes.agent_start("codex") == {
            "cwd": str(repo_dir), "argv": ["--no-daemon", "--", pointer_to(prompt_file)],
        }
        assert fakes.agent_start("claude") is None

    def test_passes_tmuxs_own_exit_code_and_error_through_without_a_refusal(
            self, env, fakes, repo_dir, prompt_file):
        failing_env = dict(env, TMUX_STUB_FAILURE="error connecting to /tmp/missing-socket (No such file or directory)")

        result = run_lateral(str(repo_dir), str(prompt_file), env=failing_env)

        assert result.returncode == 1
        assert result.stderr == "error connecting to /tmp/missing-socket (No such file or directory)\n"


class TestRefusal:
    def test_refuses_outside_tmux(self, outside_tmux_env, fakes, repo_dir, prompt_file):
        result = run_lateral(str(repo_dir), str(prompt_file), env=outside_tmux_env)

        assert_refused(result, fakes)
        assert result.stderr == f"{REFUSAL_PREFIX} - not inside tmux\n"

    def test_refuses_naming_the_repo_dir_that_does_not_exist(self, env, fakes, prompt_file, tmp_path):
        missing = tmp_path / "does-not-exist"

        result = run_lateral(str(missing), str(prompt_file), env=env)

        assert_refused(result, fakes)
        assert result.stderr == f"{REFUSAL_PREFIX} - no such dir: {missing}\n"

    def test_refuses_an_unknown_target_tool(self, env, fakes, repo_dir, prompt_file):
        result = run_lateral("--tool", "gemini", str(repo_dir), str(prompt_file), env=env)

        assert_refused(result, fakes)
        assert result.stderr == f"{REFUSAL_PREFIX} - unknown tool: gemini\n"

    def test_refuses_to_guess_the_tool_inside_a_nested_session_and_names_the_tool_override(
            self, env, fakes, repo_dir, prompt_file):
        nested_env = dict(env, CODEX_THREAD_ID="codex-parent", CLAUDE_CODE_ENTRYPOINT="cli")

        result = run_lateral(str(repo_dir), str(prompt_file), env=nested_env)

        assert_refused(result, fakes)
        assert result.stderr.startswith(
            f"{REFUSAL_PREFIX} - could not detect current tool; pass --tool claude or --tool codex (")

    def test_refuses_within_three_seconds_when_a_value_flag_is_the_last_argument(self, env, fakes):
        try:
            result = run_lateral("--tool", env=env, timeout=3)
        except subprocess.TimeoutExpired:
            pytest.fail("lateral-session.py hung on a value flag with no value")

        assert_refused(result, fakes)
        assert result.stderr == f"{REFUSAL_PREFIX} - --tool needs a value\n"


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_prints_usage_on_stdout_and_exits_zero_without_a_window(env, fakes, flag):
    result = run_lateral(flag, env=env)

    assert result.returncode == 0
    assert result.stderr == ""
    assert "Usage: lateral-session.py" in result.stdout
    assert fakes.tmux_calls() == []
