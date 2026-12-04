"""lateral-session.py: open a tmux window running claude or codex
with a prompt file as its first message, optionally copying a
hand-off first.

tmux, claude and codex are stubs: the tmux stub runs the new
window's command in a plain shell so the agent stub records the
arguments it would have received.
"""

import subprocess

import pytest
from lateral_session_support import LATERAL_SESSION, REFUSAL_PREFIX, SKILL_DIR, refusal_lines, run_lateral

LAUNCH_COMMAND = '{tool} -- "$(cat "$LATERAL_PROMPT_FILE")"'


def handoff_arguments(destination, *, tasklist, notes, scratchpad):
    return ("--handoff-dest", str(destination), "--tasklist", str(tasklist),
            "--notes", str(notes), "--scratchpad", str(scratchpad))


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

    def test_inherits_codex_without_its_daemon_when_run_through_a_symlinked_skill_directory(self, launch):
        linked_skill = launch.root / "lateral-skill"
        linked_skill.symlink_to(SKILL_DIR)

        result = run_lateral(str(launch.repo), str(launch.prompt),
                             env=dict(launch.env, CODEX_THREAD_ID="codex-parent"),
                             script=linked_skill / "scripts" / LATERAL_SESSION.name)

        assert result.returncode == 0
        assert launch.fakes.agent_start("codex") == {
            "cwd": str(launch.repo), "argv": ["--no-daemon", "--", "-- starts with dashes\nsecond line"],
        }
        assert launch.fakes.agent_start("claude") is None

    def test_passes_tmuxs_own_exit_code_and_error_through_without_a_refusal(
            self, env, fakes, repo_dir, prompt_file):
        failing_env = dict(env, TMUX_STUB_FAILURE="error connecting to /tmp/missing-socket (No such file or directory)")

        result = run_lateral(str(repo_dir), str(prompt_file), env=failing_env)

        assert result.returncode == 1
        assert result.stderr == "error connecting to /tmp/missing-socket (No such file or directory)\n"


class TestHandoff:
    def test_copies_tasklist_notes_and_scratchpad_before_the_explicitly_chosen_codex_starts(self, launch):
        destination = launch.root / "dest" / "session"
        both_markers_env = dict(launch.env, CODEX_THREAD_ID="codex-parent", CLAUDE_CODE_ENTRYPOINT="cli",
                                AGENT_STUB_WATCHED_FILE=str(destination / "tasklist.md"))

        result = run_lateral(
            "--tool", "codex",
            *handoff_arguments(destination, tasklist=launch.sources / "tasklist.md",
                               notes=launch.sources / "notes.md", scratchpad=launch.sources / "scratchpad"),
            str(launch.repo), str(launch.prompt), env=both_markers_env)

        assert result.returncode == 0
        assert (destination / "tasklist.md").read_text(encoding="utf-8") == "1. [Task] finish the parser\n"
        assert (destination / "scratchpad" / "notes.md").read_text(encoding="utf-8") == (
            "## Decisions\n- keep the cache - cheaper\n")
        assert (destination / "scratchpad" / "diff.txt").read_text(encoding="utf-8") == "diff of ação\n"
        assert (destination / "scratchpad" / "findings" / "a.txt").read_text(encoding="utf-8") == "deep finding\n"
        assert launch.fakes.agent_start("codex")["watched_file"] == "1. [Task] finish the parser\n"

    @pytest.mark.parametrize("missing_source, message", [
        ("tasklist", "missing hand-off file: {path}"),
        ("notes", "missing hand-off file: {path}"),
        ("scratchpad", "missing hand-off scratchpad: {path}"),
    ])
    def test_refuses_before_any_window_or_copy_when_a_handoff_source_is_missing(
            self, launch, missing_source, message):
        sources = {"tasklist": launch.sources / "tasklist.md", "notes": launch.sources / "notes.md",
                   "scratchpad": launch.sources / "scratchpad"}
        sources[missing_source] = launch.sources / f"gone-{missing_source}"
        destination = launch.root / "dest" / "session"

        result = run_lateral("--tool", "codex", *handoff_arguments(destination, **sources),
                             str(launch.repo), str(launch.prompt), env=launch.env)

        assert_refused(result, launch.fakes)
        assert result.stderr == f"{REFUSAL_PREFIX} - {message.format(path=sources[missing_source])}\n"
        assert not destination.exists()

    def test_leaves_the_scratchpads_symlinks_out_of_the_copy_and_reports_how_many_it_skipped(self, launch):
        outside = launch.root / "outside"
        (outside / "secrets").mkdir(parents=True)
        (outside / "id_rsa").write_text("PRIVATE KEY\n", encoding="utf-8")
        (outside / "secrets" / "token.txt").write_text("TOKEN\n", encoding="utf-8")
        scratchpad = launch.sources / "scratchpad"
        (scratchpad / "key-link").symlink_to(outside / "id_rsa")
        (scratchpad / "findings" / "secrets-link").symlink_to(outside / "secrets", target_is_directory=True)
        destination = launch.root / "dest" / "session"

        result = run_lateral(
            "--tool", "claude",
            *handoff_arguments(destination, tasklist=launch.sources / "tasklist.md",
                               notes=launch.sources / "notes.md", scratchpad=scratchpad),
            str(launch.repo), str(launch.prompt), env=launch.env)

        assert result.returncode == 0
        assert result.stderr == "lateral-session: skipped 2 symlinks in the hand-off scratchpad\n"
        copied = destination / "scratchpad"
        assert sorted(str(path.relative_to(copied)) for path in copied.rglob("*")) == [
            "diff.txt", "findings", "findings/a.txt", "notes.md",
        ]

    def test_refuses_before_any_window_or_copy_when_the_handoff_destination_is_a_symlink(self, launch):
        real_destination = launch.root / "elsewhere"
        real_destination.mkdir()
        destination = launch.root / "session-link"
        destination.symlink_to(real_destination, target_is_directory=True)

        result = run_lateral(
            "--tool", "claude",
            *handoff_arguments(destination, tasklist=launch.sources / "tasklist.md",
                               notes=launch.sources / "notes.md", scratchpad=launch.sources / "scratchpad"),
            str(launch.repo), str(launch.prompt), env=launch.env)

        assert_refused(result, launch.fakes)
        assert result.stderr == f"{REFUSAL_PREFIX} - hand-off destination is a symlink: {destination}\n"
        assert list(real_destination.iterdir()) == []

    @pytest.mark.parametrize("child", ["scratchpad", "tasklist.md"])
    def test_refuses_without_writing_through_a_symlink_already_sitting_at_a_destination_child(self, launch, child):
        outside = launch.root / "outside"
        outside.mkdir()
        target = outside / child
        if child == "scratchpad":
            target.mkdir()
        else:
            target.write_text("UNTOUCHED\n", encoding="utf-8")
        destination = launch.root / "dest" / "session"
        destination.mkdir(parents=True)
        (destination / child).symlink_to(target, target_is_directory=child == "scratchpad")

        result = run_lateral(
            "--tool", "claude",
            *handoff_arguments(destination, tasklist=launch.sources / "tasklist.md",
                               notes=launch.sources / "notes.md", scratchpad=launch.sources / "scratchpad"),
            str(launch.repo), str(launch.prompt), env=launch.env)

        assert_refused(result, launch.fakes)
        assert result.stderr == f"{REFUSAL_PREFIX} - hand-off destination entry is a symlink: {destination / child}\n"
        assert sorted(path.name for path in outside.rglob("*")) == [child]
        if child == "tasklist.md":
            assert target.read_text(encoding="utf-8") == "UNTOUCHED\n"

    @pytest.mark.parametrize("entry", ["findings", "findings/a.txt"], ids=["directory link", "nested file link"])
    def test_refuses_without_writing_through_a_symlink_deeper_inside_the_existing_destination_scratchpad(
            self, launch, entry):
        outside = launch.root / "outside"
        outside.mkdir()
        destination_scratchpad = launch.root / "dest" / "session" / "scratchpad"
        link = destination_scratchpad / entry
        link.parent.mkdir(parents=True)
        link.symlink_to(outside if entry == "findings" else outside / "a.txt", target_is_directory=entry == "findings")

        result = run_lateral(
            "--tool", "claude",
            *handoff_arguments(destination_scratchpad.parent, tasklist=launch.sources / "tasklist.md",
                               notes=launch.sources / "notes.md", scratchpad=launch.sources / "scratchpad"),
            str(launch.repo), str(launch.prompt), env=launch.env)

        assert_refused(result, launch.fakes)
        assert result.stderr == f"{REFUSAL_PREFIX} - hand-off destination entry is a symlink: {link}\n"
        assert list(outside.iterdir()) == []
        assert not (destination_scratchpad.parent / "tasklist.md").exists()

    def test_refuses_without_a_window_when_the_copy_fails_because_the_destination_sits_under_a_file(self, launch):
        blocker = launch.root / "blocker"
        blocker.write_text("not a dir", encoding="utf-8")
        destination = blocker / "session"

        result = run_lateral(
            "--tool", "claude",
            *handoff_arguments(destination, tasklist=launch.sources / "tasklist.md",
                               notes=launch.sources / "notes.md", scratchpad=launch.sources / "scratchpad"),
            str(launch.repo), str(launch.prompt), env=launch.env)

        assert_refused(result, launch.fakes)
        assert refusal_lines(result.stderr) == [f"{REFUSAL_PREFIX} - hand-off copy failed into: {destination}"]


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
