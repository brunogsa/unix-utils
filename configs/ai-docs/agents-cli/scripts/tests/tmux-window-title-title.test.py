"""tmux-window-title's default mode: Claude passing a title,
with its sanitizing, its first-title gate and its dotted-window
guard.

Usage:
  ./run-tests.py <this file>
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmux_window_title_support import FIRST_TITLE_OPTION, LAST_OPTION, ROOT_OPTION, Window, renamed, titled

REFUSAL_NOTE_PARTS = ("expected", "Do not retry")


def says_refused(err):
    """Whether stderr carries the expected-refusal note, in
    order."""
    first, second = REFUSAL_NOTE_PARTS
    return first in err and second in err[err.index(first):]


class TestPlain:
    def test_should_set_the_title_verbatim_when_no_counter_exists(self):
        assert titled("auth-fix").name() == "auth-fix"

    def test_should_collapse_whitespace_runs_into_single_hyphens(self):
        assert titled("fix the auth bug").name() == "fix-the-auth-bug"

    def test_should_drop_control_characters_from_the_title(self):
        assert titled("auth\n-fix\t").name() == "auth-fix"


class TestSemicolon:
    def test_should_set_the_window_name_verbatim_when_the_title_ends_in_a_semicolon(self):
        assert titled("foo;").name() == "foo;"

    def test_should_record_the_last_title_verbatim_when_the_title_ends_in_a_semicolon(self):
        assert titled("foo;").option(LAST_OPTION) == "foo;"


class TestStoredStateTitles:
    def test_should_render_dot_payments_ledger_fix_2_when_claude_sets_a_tail_after_the_hand_rename_to_dot_payments(self):
        window = Window()
        window.seed_rooted(".billing", ".billing/retry-fix[2]")
        window.rename(".payments")

        window.title("ledger-fix")

        assert window.name() == ".payments/ledger-fix[2]"

    def test_should_render_payments_ledger_fix_2_when_the_hand_rename_drops_the_dot(self):
        window = Window()
        window.seed_rooted(".billing", ".billing/retry-fix[2]")
        window.rename("payments")

        window.title("ledger-fix")

        assert window.name() == "payments/ledger-fix[2]"

    def test_should_take_a_whole_hand_set_name_with_a_slash_as_root_after_a_main_compaction(self):
        window = Window()
        window.seed_rooted("billing", "billing/retry-fix[2]")
        window.rename("billing/payments")

        window.title("ledger")

        assert window.name() == "billing-payments/ledger[2]"

    def test_should_keep_deps_7_as_the_stored_root_since_the_last_title_and_not_the_live_name_holds_the_count(self):
        window = Window()
        window.seed_rooted("billing", "billing/retry-fix[2]")
        window.rename("deps[7]")

        window.title("ledger")

        assert window.option(ROOT_OPTION) == "deps[7]"

    def test_should_render_the_counter_after_the_tail_as_deps_7_slash_ledger_2(self):
        window = Window()
        window.seed_rooted("billing", "billing/retry-fix[2]")
        window.rename("deps[7]")

        window.title("ledger")

        assert window.name() == "deps[7]/ledger[2]"

    def test_should_set_each_new_tail_after_a_main_compaction(self):
        window = Window()
        window.seed_rooted("billing", "billing/retry-fix[1]")

        window.title("ledger-fix")
        after_first = window.name()
        window.title("audit")

        assert (after_first, window.name()) == ("billing/ledger-fix[1]", "billing/audit[1]")

    def test_should_write_no_refusal_note_on_either_tail_after_a_main_compaction(self):
        window = Window()
        window.seed_rooted("billing", "billing/retry-fix[1]")

        errors = window.title("ledger-fix").err + window.title("audit").err

        assert errors == ""

    @pytest.mark.parametrize("dotted", [".billing", "..billing", ".-billing", " .billing", "/.billing"])
    def test_should_strip_every_leading_dot_claude_passes(self, dotted):
        window = renamed("zsh")

        window.title(dotted)

        assert window.name() == "billing"

    def test_should_exit_1_when_claude_passes_a_lone_dot(self):
        assert renamed("zsh").title(".").code == 1

    def test_should_leave_zsh_when_claude_passes_a_lone_dot(self):
        window = renamed("zsh")

        window.title(".")

        assert window.name() == "zsh"


class TestFirstTitle:
    def test_should_set_the_first_title_with_no_refusal_note_when_the_window_shows_its_pre_claude_name(self):
        window = Window()

        result = window.title("city-code")

        assert (window.name(), result.code, result.err, window.option(FIRST_TITLE_OPTION) != "") == (
            "city-code", 0, "", True)

    def test_should_refuse_a_second_title_before_the_first_main_compaction_with_exit_0_and_the_note(self):
        window = titled("city-code")

        result = window.title("retry-fix")

        assert (window.name(), result.code, says_refused(result.err)) == ("city-code", 0, True)

    def test_should_refuse_a_re_title_after_a_subagent_bump_and_keep_billing_0_plus_1(self):
        window = titled("billing", "--bump-subagent-counter")

        result = window.title("retry-fix")

        assert (window.name(), result.code) == ("billing[0+1]", 0)

    def test_should_freeze_the_first_title_as_root_when_a_second_title_was_refused(self):
        window = titled("city-code", "retry-fix", "--bump-counter")

        assert (window.option(ROOT_OPTION), window.name()) == ("city-code", "city-code[1]")

    def test_should_freeze_the_first_title_when_the_main_bump_lands_after_a_refused_re_title(self):
        window = titled("billing", "--bump-subagent-counter", "retry-fix", "--bump-counter")

        assert (window.option(ROOT_OPTION), window.name()) == ("billing", "billing[1+1]")


class TestDottedWindow:
    def test_should_leave_dot_city_code_unchanged_and_exit_0_with_the_expected_refusal_note(self):
        window = renamed(".city-code")

        result = window.title("retry-fix")

        assert (window.name(), result.code, says_refused(result.err)) == (".city-code", 0, True)

    def test_should_leave_a_window_named_only_a_dot_unchanged(self):
        window = renamed(".")

        result = window.title("retry-fix")

        assert (window.name(), result.code) == (".", 0)

    def test_should_set_the_first_title_after_a_dot_refused_call_once_the_user_drops_the_dot(self):
        window = renamed(".city-code")
        window.title("retry-fix")
        flag_after_refusal = window.option(FIRST_TITLE_OPTION)
        window.rename("city-code")

        window.title("retry-fix")

        assert (flag_after_refusal, window.name(), window.option(FIRST_TITLE_OPTION) != "") == (
            "", "retry-fix", True)

    def test_should_render_dot_city_code_0_plus_1_when_a_subagent_bump_lands_on_a_dotted_name(self):
        window = renamed(".city-code")

        window.title("--bump-subagent-counter")

        assert window.name() == ".city-code[0+1]"
