"""pytest suite for post-tmux-title-reminder.py, the
SessionStart hook that tells the first top-level Claude of a
tmux window to title it.

Each case runs the hook as a child process with a fake tmux
first on PATH (see tmux_hook_support.py); no real tmux server is
reached.
"""

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmux_hook_support import FIRST_PANE, SCRIPTS_DIR, hook_runner, in_tmux, window_with_two_panes

HOOK = "post-tmux-title-reminder.py"
run_hook = hook_runner(HOOK)
TITLE_COMMAND = "  ~/unix-utils/configs/ai-docs/agents-cli/scripts/tmux-window-title.py '<title>'"


class TestTopLevelSession:
    def test_should_tell_the_top_level_session_to_title_its_window_when_no_agent_field_is_present(self, tmp_path):
        run = run_hook(tmp_path, env=in_tmux())

        assert run.code == 0
        assert run.directive() != ""

    def test_should_still_tell_a_main_session_started_with_the_agent_flag_to_title_its_window(self, tmp_path):
        run = run_hook(tmp_path, stdin='{"agent_type":"tdd-green-coder"}', env=in_tmux())

        assert run.directive() != ""

    def test_should_treat_an_empty_agent_id_as_the_top_level_session(self, tmp_path):
        run = run_hook(tmp_path, stdin='{"agent_id":""}', env=in_tmux())

        assert run.directive() != ""

    def test_should_treat_an_unreadable_event_as_the_top_level_session(self, tmp_path):
        run = run_hook(tmp_path, stdin="not json", env=in_tmux())

        assert run.directive() != ""

    def test_should_still_fire_for_an_older_claude_code_that_sets_no_entrypoint(self, tmp_path):
        run = run_hook(tmp_path, env=in_tmux(entrypoint=None))

        assert run.directive() != ""

    def test_should_emit_the_directive_as_session_start_additional_context(self, tmp_path):
        run = run_hook(tmp_path, env=in_tmux())

        output = json.loads(run.out)
        assert output == {
            "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": run.directive()},
        }


class TestDirectiveText:
    @pytest.mark.parametrize("arguments", [(), ("--codex",)], ids=["claude", "codex"])
    def test_should_tell_lateral_sessions_to_read_the_handoff_before_choosing_a_title_from_its_goal(
        self, tmp_path, arguments
    ):
        directive = run_hook(
            tmp_path, *arguments, env={**in_tmux(), "LATERAL_PROMPT_FILE": "/tmp/lateral-handoff.md"}
        ).directive()

        assert any(
            "goal" in line and re.search(r"\bread\b.*\bhandoff\b.*\bbefore\b.*\btitle\b", line)
            for line in directive.lower().splitlines()
        )
        assert "ONCE, now" not in directive
        assert "first tool call" not in directive
        assert "gh pr view" not in directive
        assert TITLE_COMMAND in directive.splitlines()

    def test_should_carry_no_instruction_to_re_title_when_the_conversation_shifts_to_a_new_topic(self, tmp_path):
        run = run_hook(tmp_path, env=in_tmux())

        assert re.search(r"shift|new topic", run.directive(), re.IGNORECASE) is None

    def test_should_tell_claude_code_to_pick_the_goal_from_the_pr_title_then_branch_then_first_request(self, tmp_path):
        directive = run_hook(tmp_path, env=in_tmux()).directive()

        lines = directive.splitlines()
        assert "Pick the goal from the first of these sources that exists, in this order:" in lines
        assert "GOAL_SOURCE" not in directive

    def test_should_tell_codex_to_title_from_the_explicit_first_request_before_other_work(self, tmp_path):
        directive = run_hook(tmp_path, "--codex", env=in_tmux()).directive()

        assert "derive the title directly from it" in directive

    def test_should_tell_codex_to_look_up_a_pr_title_only_for_a_bare_skill_call(self, tmp_path):
        directive = run_hook(tmp_path, "--codex", env=in_tmux()).directive()

        assert any(line.startswith("Only for a bare skill call") for line in directive.splitlines())

    def test_should_name_the_python_title_script_that_exists_in_this_repository(self, tmp_path):
        directive = run_hook(tmp_path, env=in_tmux()).directive()

        assert TITLE_COMMAND in directive.splitlines()
        assert "tmux-window-title.sh" not in directive
        assert (SCRIPTS_DIR / "tmux-window-title.py").is_file()


class TestSilentCases:
    def test_should_hand_a_subagent_identified_by_agent_id_no_directive(self, tmp_path):
        run = run_hook(tmp_path, stdin='{"agent_id":"agent-a3d57f1063a3d"}', env=in_tmux())

        assert (run.code, run.out) == (0, "")

    def test_should_stay_silent_outside_tmux(self, tmp_path):
        run = run_hook(tmp_path, env={"CLAUDE_CODE_ENTRYPOINT": "cli"})

        assert (run.code, run.out) == (0, "")

    def test_should_stay_silent_for_a_headless_sdk_launch_inside_tmux(self, tmp_path):
        run = run_hook(tmp_path, env=in_tmux(entrypoint="sdk-cli"))

        assert (run.code, run.out) == (0, "")


class TestWindowOwnership:
    def test_should_tell_the_first_claude_in_a_tmux_window_to_title_it(self, tmp_path):
        tmux, _second = window_with_two_panes()

        run = run_hook(tmp_path, tmux=tmux, env=in_tmux(pane=FIRST_PANE))

        assert run.directive() != ""
        assert run.tmux.window_option("@claude_title_owner") == FIRST_PANE

    def test_should_hand_a_second_claude_in_a_window_another_claude_titles_no_directive(self, tmp_path):
        tmux, second = window_with_two_panes()
        first_run = run_hook(tmp_path, tmux=tmux, env=in_tmux(pane=FIRST_PANE))

        run = run_hook(tmp_path, tmux=first_run.tmux, env=in_tmux(pane=second))

        assert (run.code, run.out) == (0, "")
