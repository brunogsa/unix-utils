"""lateral-session.py: open a tmux window running claude or
codex with a prompt file as its first message.

tmux, claude and codex are stubs: the tmux stub runs the new
window's command in a plain shell so the agent stub records the
arguments it would have received.
"""

import subprocess

import pytest
from lateral_session_support import LATERAL_SESSION, REFUSAL_PREFIX, SKILL_DIR, refusal_lines, run_lateral

LAUNCH_COMMAND = '{tool} -- "$(cat "$LATERAL_PROMPT_FILE")"'


def assert_refused(result, fakes):
    assert result.returncode == 2
    assert result.stdout == ""
    assert refusal_lines(result.stderr) != []
    assert fakes.tmux_calls() == []


class TestLaunch:
    def test_opens_one_unnamed_window_in_the_repo_running_claude_with_double_dash_then_the_prompt(
            self, env, fakes, repo_dir, prompt_file):
        result = run_lateral(str(repo_dir), str(prompt_file), env=dict(env, CLAUDE_CODE_ENTRYPOINT="cli"))

        assert result.returncode == 0
        assert result.stdout == ""
        assert fakes.tmux_calls() == [[
            "new-window", "-c", str(repo_dir), "-e", f"LATERAL_PROMPT_FILE={prompt_file}",
            LAUNCH_COMMAND.format(tool="claude"),
        ]]
        assert fakes.agent_start("claude") == {
            "cwd": str(repo_dir), "argv": ["--", "-- starts with dashes\nsecond line"],
        }

    def test_delivers_a_30000_byte_prompt_full_of_shell_syntax_from_a_path_with_a_space_and_a_quote(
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
        assert fakes.agent_start("claude")["argv"] == ["--", body.removesuffix("\n")]

    def test_inherits_codex_without_its_daemon_when_run_through_a_symlinked_skill_directory(
            self, env, fakes, repo_dir, prompt_file, tmp_path):
        linked_skill = tmp_path / "lateral-skill"
        linked_skill.symlink_to(SKILL_DIR)

        result = run_lateral(str(repo_dir), str(prompt_file),
                             env=dict(env, CODEX_THREAD_ID="codex-parent"),
                             script=linked_skill / "scripts" / LATERAL_SESSION.name)

        assert result.returncode == 0
        assert fakes.agent_start("codex") == {
            "cwd": str(repo_dir), "argv": ["--no-daemon", "--", "-- starts with dashes\nsecond line"],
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
