"""pytest suite for
post-tmux-retitle-reminder-after-compaction.py, the
SessionStart:compact hook that tells the Claude owning a tmux
window to re-derive its title's tail.

Each case runs the hook as a child process with a fake tmux
first on PATH (see tmux_hook_support.py); no real tmux server is
reached.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmux_hook_support import FIRST_PANE, OWNER_OPTION, hook_runner, in_tmux, window_with_two_panes

HOOK = "post-tmux-retitle-reminder-after-compaction.py"
run_hook = hook_runner(HOOK)
TAIL_COMMAND = "  ~/unix-utils/configs/ai-docs/agents-cli/scripts/tmux-window-title.py '<tail>'"


class TestTopLevelSession:
    def test_should_tell_the_main_session_to_re_assess_its_title_when_no_agent_field_is_present(self, tmp_path):
        run = run_hook(tmp_path, env=in_tmux())

        assert run.code == 0
        assert run.directive().startswith("A compaction just happened.")

    def test_should_still_tell_a_main_session_started_with_the_agent_flag_to_re_assess_its_title(self, tmp_path):
        run = run_hook(tmp_path, stdin='{"agent_type":"tdd-green-coder"}', env=in_tmux())

        assert run.directive() != ""

    def test_should_name_the_python_title_script_for_the_tail_refresh(self, tmp_path):
        directive = run_hook(tmp_path, env=in_tmux()).directive()

        assert TAIL_COMMAND in directive.splitlines()
        assert "tmux-window-title.sh" not in directive


class TestSilentCases:
    def test_should_hand_a_compacting_subagent_identified_by_agent_id_no_directive(self, tmp_path):
        run = run_hook(tmp_path, stdin='{"agent_id":"agent-a3d57f1063a3d"}', env=in_tmux())

        assert (run.code, run.out) == (0, "")

    def test_should_stay_silent_outside_tmux(self, tmp_path):
        run = run_hook(tmp_path, env={"CLAUDE_CODE_ENTRYPOINT": "cli"})

        assert (run.code, run.out) == (0, "")

    def test_should_stay_silent_for_a_headless_sdk_launch_inside_tmux(self, tmp_path):
        run = run_hook(tmp_path, env=in_tmux(entrypoint="sdk-cli"))

        assert (run.code, run.out) == (0, "")


class TestWindowOwnership:
    def test_should_tell_the_claude_that_owns_the_tmux_window_to_re_assess_its_title(self, tmp_path):
        tmux, _other = window_with_two_panes()
        tmux.set_window_option(OWNER_OPTION, FIRST_PANE)

        run = run_hook(tmp_path, tmux=tmux, env=in_tmux(pane=FIRST_PANE))

        assert run.directive() != ""

    def test_should_hand_a_compacting_claude_that_does_not_own_the_window_no_directive(self, tmp_path):
        tmux, other = window_with_two_panes()
        tmux.set_window_option(OWNER_OPTION, FIRST_PANE)

        run = run_hook(tmp_path, tmux=tmux, env=in_tmux(pane=other))

        assert (run.code, run.out) == (0, "")

    def test_should_only_check_ownership_and_never_claim_an_unowned_window(self, tmp_path):
        tmux, other = window_with_two_panes()

        run = run_hook(tmp_path, tmux=tmux, env=in_tmux(pane=other))

        assert run.tmux.window_option(OWNER_OPTION) == ""
