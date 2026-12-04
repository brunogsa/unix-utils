"""tmux-window-title's compaction counter and frozen root, driven
by --bump-counter and --bump-subagent-counter on a fake tmux window.

Usage:
  ./run-tests.py <this file>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmux_window_title_support import Window, titled


class TestCounter:
    def test_should_start_the_compaction_counter_at_1(self):
        assert titled("auth-fix", "--bump-counter").name() == "auth-fix[1]"

    def test_should_increment_the_counter_on_each_later_compaction(self):
        window = titled("auth-fix", "--bump-counter", "--bump-counter", "--bump-counter")

        assert window.name() == "auth-fix[3]"

    def test_should_render_a_subagent_bump_alone_as_0_plus_1_when_no_main_compaction_happened_yet(self):
        assert titled("auth-fix", "--bump-subagent-counter").name() == "auth-fix[0+1]"

    def test_should_render_1_plus_1_after_a_main_compaction_followed_by_a_subagent_compaction(self):
        window = titled("auth-fix", "--bump-counter", "--bump-subagent-counter")

        assert window.name() == "auth-fix[1+1]"

    def test_should_render_1_plus_1_after_a_subagent_compaction_followed_by_a_main_compaction(self):
        window = titled("auth-fix", "--bump-subagent-counter", "--bump-counter")

        assert window.name() == "auth-fix[1+1]"

    def test_should_render_0_plus_2_after_two_subagent_compactions_with_no_main_compaction(self):
        window = titled("auth-fix", "--bump-subagent-counter", "--bump-subagent-counter")

        assert window.name() == "auth-fix[0+2]"

    def test_should_preserve_an_existing_split_counter_when_the_title_is_reset_to_a_new_base(self):
        assert titled("--bump-subagent-counter", "db-store").name() == "db-store[0+1]"

    def test_should_bump_a_counter_with_a_leading_zero_as_a_decimal_number(self):
        window = Window()
        window.inject_counter("auth-fix[09]")

        window.title("--bump-counter")

        assert window.name() == "auth-fix[10]"


class TestRoot:
    def test_should_prefix_a_drifted_title_with_the_frozen_root(self):
        assert titled("auth-fix", "--bump-counter", "db-store").name() == "auth-fix/db-store[1]"

    def test_should_freeze_the_one_pre_compaction_title_as_root(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        assert window.option("@claude_root_title") == "auth-fix"

    def test_should_not_re_root_a_title_that_already_carries_its_root(self):
        window = titled("auth-fix", "--bump-counter", "db-store", "--bump-counter", "--bump-counter")

        assert window.name() == "auth-fix/db-store[3]"

    def test_should_keep_anchoring_to_the_original_root_after_several_topic_shifts(self):
        window = titled("auth-fix", "--bump-counter", "token-refresh", "--bump-counter", "db-store")

        assert window.name() == "auth-fix/db-store[2]"

    def test_should_not_drop_a_compact_focus_word_that_repeats_one_already_in_the_root(self):
        window = titled("tmux-titles", "--bump-counter", "tmux-titles-cap")

        assert window.name() == "tmux-titles/tmux-titles[1]"

    def test_should_render_the_compact_focus_label_when_it_is_a_substring_of_the_root_not_just_equal_to_it(self):
        assert titled("auth-fix", "--bump-counter", "auth").name() == "auth-fix/auth[1]"

    def test_should_render_bare_when_the_current_work_returns_to_the_root(self):
        window = titled("auth-fix", "--bump-counter", "token-refresh", "auth-fix")

        assert window.name() == "auth-fix[1]"

    def test_should_fold_a_caller_supplied_slash_into_a_hyphen(self):
        assert titled("auth-fix", "--bump-counter", "a/b").name() == "auth-fix/a-b[1]"

    def test_should_not_freeze_a_root_from_the_users_pre_claude_window_name(self):
        window = Window()
        window.rename("zsh")

        window.title("--bump-counter")
        window.title("auth-fix")

        assert window.name() == "auth-fix[1]"

    def test_should_freeze_no_root_from_a_subagent_bump_alone(self):
        window = titled("--bump-subagent-counter", "db-store")

        assert (window.name(), window.option("@claude_root_title")) == ("db-store[0+1]", "")

    def test_should_freeze_the_root_at_the_title_current_when_the_main_bump_lands(self):
        window = titled("--bump-subagent-counter", "db-store", "--bump-counter")

        assert window.name() == "db-store[1+1]"


class TestStoredStateBumps:
    def test_should_render_ebs_report_27_plus_2_when_a_main_bump_lands_on_a_pre_rollout_ebs_report_26_plus_2(self):
        window = Window()
        window.rename("ebs-report[26+2]")

        window.title("--bump-counter")

        assert window.name() == "ebs-report[27+2]"

    def test_should_render_dot_payments_3_when_a_main_bump_follows_a_hand_rename_of_a_rooted_window(self):
        window = Window()
        window.seed_rooted(".billing", ".billing/retry-fix[2]")
        window.rename(".payments")

        window.title("--bump-counter")

        assert window.name() == ".payments[3]"

    def test_should_render_dot_payments_2_plus_1_when_a_subagent_bump_follows_the_hand_rename(self):
        window = Window()
        window.seed_rooted(".billing", ".billing/retry-fix[2]")
        window.rename(".payments")

        window.title("--bump-subagent-counter")

        assert window.name() == ".payments[2+1]"

    def test_should_fold_a_slash_and_cap_the_root_at_16_chars_for_a_hand_set_name_without_a_leading_dot(self):
        window = titled("retry-fix")
        window.rename("billing/payments-v2-migration")

        window.title("--bump-counter")

        assert window.option("@claude_root_title") == "billing-payments"

    def test_should_fold_a_slash_and_cap_the_root_at_16_chars_counting_the_leading_dot(self):
        window = titled("retry-fix")
        window.rename(".billing/payments-v2-migration")

        window.title("--bump-counter")

        assert window.option("@claude_root_title") == ".billing-payment"

    def test_should_keep_a_16_char_hand_set_root_whole(self):
        window = titled("retry-fix")
        window.rename("billing-payments")

        window.title("--bump-counter")

        assert window.option("@claude_root_title") == "billing-payments"

    def test_should_cut_a_17_char_hand_set_root_to_16(self):
        window = titled("retry-fix")
        window.rename("billing-payments2")

        window.title("--bump-counter")

        assert window.option("@claude_root_title") == "billing-payments"

    def test_should_freeze_dot_city_code_as_root_at_the_first_main_compaction(self):
        window = Window()
        window.rename(".city-code")
        window.set_option("@claude_prev_window_name", "zsh")
        window.set_last_title(".city-code")

        window.title("--bump-counter")
        window.title("retry-fix")

        assert (window.name(), window.option("@claude_root_title")) == (".city-code/retry-fix[1]", ".city-code")

    def test_should_freeze_a_dotted_pre_claude_name_as_root_despite_the_pre_claude_name_guard(self):
        window = Window()
        window.rename(".city-code")
        window.set_option("@claude_prev_window_name", ".city-code")
        window.set_last_title(".city-code")

        window.title("--bump-counter")
        window.title("retry-fix")

        assert window.name() == ".city-code/retry-fix[1]"

    def test_should_freeze_a_lone_dot_as_root_and_render_dot_slash_retry_fix_1(self):
        window = Window()
        window.rename(".")
        window.set_option("@claude_prev_window_name", ".")
        window.set_last_title(".")

        window.title("--bump-counter")
        window.title("retry-fix")

        assert (window.name(), window.option("@claude_root_title")) == ("./retry-fix[1]", ".")

    def test_should_freeze_the_first_title_after_a_rootless_first_main_compaction_as_root(self):
        window = Window()
        window.rename("zsh")

        window.title("--bump-counter")
        window.title("billing")
        window.title("retry-fix")

        assert (window.option("@claude_root_title"), window.name()) == ("billing", "billing/retry-fix[1]")

    def test_should_not_capture_the_automatic_rename_flag_on_a_title_or_a_bump(self):
        window = titled("auth-fix", "--bump-counter")

        assert window.option("@claude_prev_auto_rename") == ""


class TestBumpNote:
    def test_should_tell_claude_to_pass_the_session_goal_first_when_no_root_froze(self):
        window = Window()
        window.rename("zsh")

        result = window.title("--bump-counter")

        assert "session goal" in result.out

    def test_should_print_no_note_when_the_bump_freezes_a_root(self):
        window = titled("billing")

        assert window.title("--bump-counter").out == ""

    def test_should_print_no_note_when_a_root_is_already_frozen(self):
        window = titled("billing")
        window.set_option("@claude_root_title", "billing")

        assert window.title("--bump-counter").out == ""
