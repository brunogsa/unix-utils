"""tmux-window-title --reset-counter, the SessionStart reset that
sheds the counter and the root so a new session starts clean.

Usage:
  ./run-tests.py <this file>
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmux_window_title_support import (
    FIRST_TITLE_OPTION,
    LAST_OPTION,
    PREV_AUTO_RENAME_OPTION,
    PREV_NAME_OPTION,
    ROOT_OPTION,
    Window,
    renamed,
    titled,
)


def reset(window, source=None):
    """Run the reset with SessionStart's stdin for `source`, or
    with empty stdin when `source` is None."""
    stdin = "" if source is None else json.dumps({"source": source})
    return window.title("--reset-counter", stdin=stdin)


class TestReset:
    def test_should_shed_both_the_counter_and_the_root_prefix(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        reset(window)

        assert window.name() == "db-store"

    def test_should_shed_both_halves_of_a_split_counter_on_reset(self):
        window = titled("auth-fix", "--bump-counter", "--bump-subagent-counter", "db-store")

        reset(window)

        assert window.name() == "db-store"

    def test_should_release_the_frozen_root_so_the_new_sessions_first_title_becomes_the_next_root(self):
        window = titled("auth-fix", "--bump-counter", "--bump-subagent-counter", "db-store")
        reset(window)

        for step in ("api-cache", "--bump-counter", "next-step"):
            window.title(step)

        assert window.name() == "api-cache/next-step[1]"

    def test_should_anchor_the_next_session_to_its_own_first_title(self):
        window = titled("auth-fix", "--bump-counter", "db-store")
        reset(window)

        for step in ("api-cache", "--bump-counter", "next-step"):
            window.title(step)

        assert window.name() == "api-cache/next-step[1]"

    def test_should_release_the_root_before_the_no_counter_early_return(self):
        window = titled("auth-fix", "--bump-counter", "db-store")
        reset(window)
        reset(window)

        for step in ("api-cache", "--bump-counter", "next-step"):
            window.title(step)

        assert window.name() == "api-cache/next-step[1]"

    def test_should_leave_a_window_claude_never_titled_untouched(self):
        window = renamed("zsh")

        reset(window)

        assert window.name() == "zsh"

    def test_should_have_captured_the_pre_claude_name_before_the_reset(self):
        window = titled("auth-fix", "--bump-counter")

        assert window.option(PREV_NAME_OPTION) != ""

    def test_should_unset_the_captured_pre_claude_window_name(self):
        window = titled("auth-fix", "--bump-counter")

        reset(window, "clear")

        assert window.option(PREV_NAME_OPTION) == ""

    def test_should_unset_the_leftover_captured_automatic_rename_value(self):
        window = titled("auth-fix", "--bump-counter")
        window.set_option(PREV_AUTO_RENAME_OPTION, "on")

        reset(window, "clear")

        assert window.option(PREV_AUTO_RENAME_OPTION) == ""

    def test_should_leave_the_pre_claude_name_uncaptured_after_rendering_the_bare_label(self):
        window = renamed("zsh")
        window.title("--bump-subagent-counter")
        window.tmux.unset_pane_option(PREV_NAME_OPTION)

        reset(window, "startup")

        assert window.option(PREV_NAME_OPTION) == ""


class TestResetBySource:
    def test_should_render_the_bare_compact_focus_label_on_source_clear(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        reset(window, "clear")

        assert window.name() == "db-store"

    def test_should_release_the_frozen_root_on_source_clear(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        reset(window, "clear")

        assert window.option(ROOT_OPTION) == ""

    def test_should_unset_the_first_title_flag_on_source_clear(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        reset(window, "clear")

        assert window.option(FIRST_TITLE_OPTION) == ""

    def test_should_store_zsh_without_its_counter_as_the_last_title_on_source_clear(self):
        window = renamed("zsh")
        window.title("--bump-subagent-counter")

        reset(window, "clear")

        assert window.option(LAST_OPTION) == "zsh"

    def test_should_render_the_never_titled_zsh_0_plus_1_as_zsh_on_source_clear(self):
        window = renamed("zsh")
        window.title("--bump-subagent-counter")

        reset(window, "clear")

        assert window.name() == "zsh"

    def test_should_keep_the_users_dotted_root_on_source_clear(self):
        window = Window()
        window.inject_counter(".cityCode/is-cleanup[7+2]")

        reset(window, "clear")

        assert window.name() == ".cityCode"

    def test_should_render_the_bare_label_on_source_startup(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        reset(window, "startup")

        assert window.name() == "db-store"

    def test_should_leave_the_last_title_set_to_the_bare_label_on_source_startup(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        reset(window, "startup")

        assert window.option(LAST_OPTION) == "db-store"

    def test_should_unset_the_first_title_flag_on_source_startup(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        reset(window, "startup")

        assert window.option(FIRST_TITLE_OPTION) == ""

    def test_should_still_reset_with_the_bare_label_when_stdin_is_malformed_json(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        window.title("--reset-counter", stdin="not json at all\n")

        assert window.name() == "db-store"

    @pytest.mark.parametrize("source", ["startup", "clear", "resume", "fork"])
    def test_should_allow_a_new_first_title_after_a_reset_from_every_session_start_source(self, source):
        window = titled("billing", "--bump-counter")
        reset(window, source)

        result = window.title("ledger")

        assert (window.name(), result.code, result.err) == ("ledger", 0, "")

    def test_should_render_ledger_bare_after_a_reset_with_source_resume_inside_a_rooted_session(self):
        window = titled("billing", "--bump-counter", "ledger")

        reset(window, "resume")

        assert window.name() == "ledger"

    def test_should_keep_the_users_dotted_root_dot_city_code_when_a_resume_reset_sheds_the_counter_of_a_restored_window(self):
        window = renamed(".cityCode/is-cleanup[7+2]")

        reset(window, "resume")

        assert window.name() == ".cityCode"

    def test_should_refuse_a_claude_title_on_the_restored_dotted_window_after_the_resume_reset(self):
        window = renamed(".cityCode/is-cleanup[7+2]")
        reset(window, "resume")

        window.title("new-account")

        assert window.name() == ".cityCode"

    def test_should_keep_the_dotted_root_dot_city_code_through_the_next_compaction_after_the_resume_reset(self):
        window = renamed(".cityCode/is-cleanup[7+2]")
        reset(window, "resume")

        window.title("new-account")
        window.title("--bump-counter")

        assert window.name() == ".cityCode[1]"

    def test_should_render_ledger_then_ledger_x_1_after_a_resume_on_a_pane_left_with_root_billing_and_counter_3(self):
        window = titled("billing", "--bump-counter", "--bump-counter", "--bump-counter")
        reset(window, "resume")

        window.title("ledger")
        after_title = window.name()
        window.title("--bump-counter")
        window.title("x")

        assert (after_title, window.name()) == ("ledger", "ledger/x[1]")

    def test_should_count_from_1_and_freeze_ledger_as_root_after_a_reset_with_source_startup(self):
        window = titled("billing", "--bump-counter", "--bump-counter", "--bump-counter")
        reset(window, "startup")

        window.title("ledger")
        window.title("--bump-counter")
        after_bump = window.name()
        window.title("x")

        assert (after_bump, window.name()) == ("ledger[1]", "ledger/x[1]")

    def test_should_allow_the_first_title_after_a_resume_reset_on_a_pane_with_prev_zsh_and_a_rooted_title(self):
        window = renamed("zsh")
        window.title("billing")
        window.title("--bump-counter")
        reset(window, "resume")

        result = window.title("ledger")

        assert (window.name(), result.code, result.err) == ("ledger", 0, "")

    def test_should_allow_the_first_title_after_a_startup_reset_with_a_stale_prev_left_by_a_crash(self):
        window = Window()
        window.set_option(PREV_NAME_OPTION, "zsh")
        window.rename("billing")
        reset(window, "startup")

        result = window.title("ledger")

        assert (window.name(), result.code, result.err) == ("ledger", 0, "")
