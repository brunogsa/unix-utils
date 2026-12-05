"""tmux-window-title's length caps: a 16-char bare title, and
the 16-char head plus 16-char tail a counted title splits into.

Usage:
  ./run-tests.py <this file>
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmux_window_title_support import Window, titled

ABSURD_COUNT = "123456789012345678901234567890"


def with_injected_counter(window, name, next_title):
    """Show `name` as the script's own last title, then
    retitle."""
    window.inject_counter(name)
    return window.title(next_title)


class TestCap:
    def test_should_cap_a_counter_less_title_at_16_chars(self):
        assert titled("abcdefghijklmnopqrstuvwxyz").name() == "abcdefghijklmnop"

    def test_should_cap_a_rooted_title_at_32_chars_counter_included(self):
        window = titled("verylongrootname", "--bump-counter", "verylongcurrentwork")

        assert window.name() == "verylongrootname/verylongcurr[1]"

    def test_should_render_a_rooted_title_exactly_32_chars_wide(self):
        window = titled("verylongrootname", "--bump-counter", "verylongcurrentwork")

        assert len(window.name()) == 32

    def test_should_not_hand_a_short_roots_unused_room_to_the_compact_focus_label(self):
        assert titled("ab", "--bump-counter", "verylongcurrentwork").name() == "ab/verylongcurr[1]"

    def test_should_keep_a_two_digit_counter_whole_and_shrink_only_the_label(self):
        window = titled("verylongrootname", "--bump-counter", "verylongcurrentwork", *["--bump-counter"] * 9)

        assert window.name() == "verylongrootname/verylongcur[10]"

    def test_should_drop_a_trailing_hyphen_the_label_truncation_cut_leaves(self):
        assert titled("auth-fix", "--bump-counter", "bbbbbbbbbbb-cc").name() == "auth-fix/bbbbbbbbbbb[1]"

    def test_should_drop_a_trailing_hyphen_the_root_truncation_cut_leaves(self):
        window = titled("aaaaaaaaaaaaaa-z", "--bump-counter")

        with_injected_counter(window, "aaaaaaaaaaaaaa-z[123456789012345]", "aaaaaaaaaaaaaa-z")

        assert window.name() == "aaaaaaaaaaaaaa[123456789012345]"

    def test_should_shrink_only_the_label_to_keep_a_two_half_split_suffix_whole(self):
        window = titled(
            "verylongrootname", "--bump-counter", "verylongcurrentwork", "--bump-counter",
            "--bump-counter", "--bump-subagent-counter", "--bump-subagent-counter",
        )

        assert window.name() == "verylongrootname/verylongcu[3+2]"

    def test_should_render_a_split_counter_title_exactly_32_chars_wide(self):
        window = titled(
            "verylongrootname", "--bump-counter", "verylongcurrentwork", "--bump-counter",
            "--bump-counter", "--bump-subagent-counter", "--bump-subagent-counter",
        )

        assert len(window.name()) == 32

    @pytest.mark.parametrize("digit_count", range(1, 15))
    def test_should_keep_the_root_at_16_chars_for_every_counter_width_up_to_16(self, digit_count):
        window = titled("aaaaaaaaaaaaaaaa", "--bump-counter", "bbbbbbbbbbbbbbbbbbbb")

        with_injected_counter(window, f"aaaaaaaaaaaaaaaa[{'1' * digit_count}]", "bbbbbbbbbbbbbbbbbbbb")

        assert window.name()[:16] == "aaaaaaaaaaaaaaaa"

    def test_should_cut_an_unrooted_base_to_16_chars_before_appending_the_counter(self):
        window = Window()
        window.rename("seed[3+2]")

        window.title("abcdefghijklmnopqrst")

        assert window.name() == "abcdefghijklmnop[3+2]"

    def test_should_not_crash_when_the_counter_suffix_alone_already_exceeds_the_cap(self):
        window = titled("aaaa-bbbb-cccc-d", "--bump-counter")

        result = with_injected_counter(window, f"aaaa-bbbb-cccc-d[{ABSURD_COUNT}]", "eeee-ffff-gggg-h")

        assert result.code == 0

    def test_should_drop_the_text_entirely_rather_than_mangle_it_when_the_counter_alone_overflows_the_cap(self):
        window = titled("aaaa-bbbb-cccc-d", "--bump-counter")

        with_injected_counter(window, f"aaaa-bbbb-cccc-d[{ABSURD_COUNT}]", "eeee-ffff-gggg-h")

        assert window.name() == f"[{ABSURD_COUNT}]"

    def test_should_print_no_error_when_an_unrooted_counter_alone_overflows_the_cap(self):
        window = Window()
        window.rename(f"seed[{ABSURD_COUNT}]")

        assert window.title("newbase").err == ""

    def test_should_drop_the_text_entirely_rather_than_mangle_it_when_there_is_no_root_to_fall_back_on(self):
        window = Window()
        window.rename(f"seed[{ABSURD_COUNT}]")

        window.title("newbase")

        assert window.name() == f"[{ABSURD_COUNT}]"

    def test_should_render_a_single_label_char_at_a_14_char_counter_width(self):
        window = titled("aaaaaaaaaaaaaaaa", "--bump-counter")

        with_injected_counter(window, "aaaaaaaaaaaaaaaa[123456789012]", "bbbbbbbbbbbbbbbb")

        assert window.name() == "aaaaaaaaaaaaaaaa/b[123456789012]"

    def test_should_drop_the_label_entirely_at_a_15_char_counter_width(self):
        window = titled("aaaaaaaaaaaaaaaa", "--bump-counter")

        with_injected_counter(window, "aaaaaaaaaaaaaaaa[1234567890123]", "bbbbbbbbbbbbbbbb")

        assert window.name() == "aaaaaaaaaaaaaaaa[1234567890123]"

    def test_should_clamp_the_head_room_without_going_negative_at_a_wide_counter(self):
        window = titled("aaaaaaaaaaaaaaaa", "--bump-counter")

        with_injected_counter(window, "aaaaaaaaaaaaaaaa[12345678901234567890]", "bbbbbbbbbbbbbbbb")

        assert window.name() == "aaaaaaaaaa[12345678901234567890]"
