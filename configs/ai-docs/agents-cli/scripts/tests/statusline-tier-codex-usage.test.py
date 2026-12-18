import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from statusline_tier.codex_usage import (
    find_rate_limit_snapshot,
    format_countdown,
    format_usage_bar,
    format_usage_window,
    read_usage_window_text,
)

NOW = 1_790_000_000


def fixed_time():
    return NOW


def window(minutes, used_percent, seconds_left=None):
    row = {"window_minutes": minutes, "used_percent": used_percent}
    if seconds_left is not None:
        row["resets_at"] = NOW + seconds_left
    return row


def state_with_snapshots(*snapshots):
    return {"account": {"rate_limits": list(snapshots)}}


def test_prefers_a_codex_snapshot_to_an_earlier_unrelated_one():
    other = {"limit_id": "other", "primary_limit": window(300, 92)}
    codex = {"limit_id": "codex", "primary_limit": window(300, 17)}

    assert find_rate_limit_snapshot(state_with_snapshots(other, codex)) is codex
    assert find_rate_limit_snapshot(state_with_snapshots(other)) is other


@pytest.mark.parametrize("state", [{}, state_with_snapshots(), {"account": {"rate_limits": "unavailable"}}])
def test_missing_snapshots_render_neither_slot(state):
    assert read_usage_window_text(state, 0, fixed_time) is None
    assert read_usage_window_text(state, 1, fixed_time) is None


@pytest.mark.parametrize("seconds_left, text", [
    pytest.param(-63, "0m", id="already-reset"),
    pytest.param(119, "1m", id="round-down"),
    pytest.param(3_660, "1hr 1m", id="hours-and-minutes"),
    pytest.param(86_460, "1d 0hr 1m", id="days-include-zero-hours"),
])
def test_countdown_uses_complete_time_units(seconds_left, text):
    assert format_countdown(seconds_left) == text


@pytest.mark.parametrize("used_percent, elapsed, bar", [
    pytest.param(24, None, "▓▓░░░░░░░░", id="no-cursor"),
    pytest.param(15, None, "▓▓░░░░░░░░", id="rounds-half-cell-to-nearest-even"),
    pytest.param(24, 0.5, "▓▓░░░│░░░░", id="cursor-in-empty-cells"),
    pytest.param(125, 1.25, "▓▓▓▓▓▓▓▓▓│", id="right-edge-clamp"),
    pytest.param(85, -0.25, "│▓▓▓▓▓▓▓░░", id="left-edge-clamp"),
])
def test_usage_bar_fills_cells_and_places_the_cursor(used_percent, elapsed, bar):
    assert format_usage_bar(used_percent, elapsed) == bar


@pytest.mark.parametrize("minutes, text", [
    pytest.param(90, "90m 18%", id="fractional-hour"),
    pytest.param(300, "5h 18%", id="whole-hours"),
    pytest.param(10_080, "7d 18%", id="whole-days"),
])
def test_window_without_reset_renders_only_its_duration_and_usage(minutes, text):
    assert format_usage_window(window(minutes, 17.6), fixed_time) == text


def test_window_with_reset_renders_usage_bar_and_countdown():
    assert format_usage_window(window(300, 20, 9_000), fixed_time) == "5h 20% ▓▓░░░│░░░░ in 2hr 30m"


@pytest.mark.parametrize("primary, secondary, expected", [
    pytest.param(window(10_080, 7), window(300, 17), ("5h 17%", "7d 7%"), id="weekly-window-listed-first"),
    pytest.param(window(10_080, 7), window(1_440, 39), (None, "1d 39%"), id="shortest-non-five-hour-window"),
    pytest.param(window(300, 17), window(300, 80), ("5h 17%", None), id="duplicate-five-hour-window"),
    pytest.param(window(299, 17), None, (None, "299m 17%"), id="only-exactly-five-hours-uses-first-slot"),
])
def test_selects_usage_widgets_by_window_length(primary, secondary, expected):
    state = state_with_snapshots({"primary_limit": primary, "secondary_limit": secondary})

    assert tuple(read_usage_window_text(state, position, fixed_time) for position in (0, 1)) == expected


def test_lengthless_window_reports_its_error_in_its_original_slot():
    state = state_with_snapshots({"primary_limit": window(None, 8), "secondary_limit": window(300, 17)})

    with pytest.raises(ValueError) as error:
        read_usage_window_text(state, 0, fixed_time)
    assert str(error.value) == "rate-limit window carries no window_minutes"
    assert read_usage_window_text(state, 1, fixed_time) == "5h 17%"


def test_a_lone_lengthless_window_leaves_the_second_slot_empty():
    state = state_with_snapshots({"primary_limit": window(None, 8)})

    assert read_usage_window_text(state, 1, fixed_time) is None


def test_usage_widget_passes_the_current_time_to_its_reset_countdown():
    state = state_with_snapshots({"primary_limit": window(300, 20, 9_000)})

    assert read_usage_window_text(state, 0, fixed_time) == "5h 20% ▓▓░░░│░░░░ in 2hr 30m"
