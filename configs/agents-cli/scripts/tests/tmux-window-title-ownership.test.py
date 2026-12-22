"""Which Claude may title a tmux window: the --claim-owner,
--is-owner and --release-owner modes, the ownership gate on
every other mode, and the headless-session guard on the hook
modes.

Usage:
  ./run-tests.py <this file>
"""

import fcntl
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_tmux import FIRST_PANE
from tmux_window_title_support import FIRST_TITLE_OPTION, OWNER_OPTION, ROOT_OPTION, Window, renamed, titled

HEADLESS = "sdk-cli"


def two_panes():
    """A window with a second pane split off the first; the
    first pane holds the title, already claimed."""
    window = Window()
    return window, window.tmux.split(FIRST_PANE)


def owner_window_with_a_second_pane():
    """The first pane titled and compacted once, plus a second
    pane in the same window."""
    window, second = two_panes()
    window.title("--claim-owner")
    window.title("billing-sync")
    window.title("--bump-counter")
    return window, second


def release(window, reason, pane=FIRST_PANE, entrypoint="cli"):
    stdin = json.dumps({"reason": reason})
    return window.title("--release-owner", stdin=stdin, env=window.env(pane, entrypoint))


def test_session_end_during_a_codex_bump_leaves_the_window_unowned(monkeypatch):
    session = "81f91d77-718a-4c06-98cd-ccbd0821aa95"
    event = json.dumps({"session_id": session})
    window = Window()
    window.title("--claim-owner", "--hook-session", stdin=event)
    window.title("billing")
    session_read = Event()
    release_attempted = Event()
    run_tmux = window.tmux.run
    flock = fcntl.flock

    def pause_after_session_read(arguments):
        result = run_tmux(arguments)
        if result[1].strip() == session and not session_read.is_set():
            session_read.set()
            assert release_attempted.wait(timeout=5)
        return result

    def observe_competing_lock(descriptor, operation):
        if session_read.is_set():
            release_attempted.set()
        return flock(descriptor, operation)

    monkeypatch.setattr(window.tmux, "run", pause_after_session_read)
    monkeypatch.setattr(fcntl, "flock", observe_competing_lock)
    with ThreadPoolExecutor(max_workers=1) as worker:
        bump = worker.submit(window.title, "--bump-counter", "--hook-session", stdin=event)
        assert session_read.wait(timeout=5)
        try:
            window.title("--release-owner", stdin=json.dumps({"session_id": session, "reason": "other"}))
        finally:
            release_attempted.set()
        assert bump.result().code == 0

    assert (window.name(), window.owner()) == ("billing[1]", "")


class TestClaim:
    def test_should_let_the_first_pane_claim_the_window_title(self):
        window, _second = two_panes()
        window.release()

        assert window.title("--claim-owner").code == 0

    def test_should_refuse_a_second_pane_in_the_same_window_with_exit_1(self):
        window, second = two_panes()
        window.release()
        window.title("--claim-owner")

        assert window.title("--claim-owner", pane=second).code == 1

    def test_should_keep_the_first_pane_as_owner_after_the_second_panes_claim(self):
        window, second = two_panes()
        window.release()
        window.title("--claim-owner")

        window.title("--claim-owner", pane=second)

        assert window.owner() == FIRST_PANE

    def test_should_let_a_live_pane_claim_a_window_whose_recorded_owner_pane_was_killed(self):
        window, second = two_panes()
        window.tmux.set_window_option(OWNER_OPTION, second)
        window.tmux.kill_pane(second)

        assert window.title("--claim-owner").code == 0

    def test_should_record_the_live_pane_as_owner_after_taking_over_from_a_killed_pane(self):
        window, second = two_panes()
        window.tmux.set_window_option(OWNER_OPTION, second)
        window.tmux.kill_pane(second)

        window.title("--claim-owner")

        assert window.owner() == FIRST_PANE

    def test_should_let_a_pane_take_over_from_an_owner_moved_to_another_window(self):
        window, second = two_panes()
        window.tmux.set_window_option(OWNER_OPTION, second)
        window.tmux.break_pane(second)

        window.title("--claim-owner")

        assert window.owner() == FIRST_PANE

    def test_should_refuse_a_claim_while_the_recorded_owner_pane_lives_in_the_window(self):
        window, second = two_panes()
        window.tmux.set_window_option(OWNER_OPTION, second)

        assert window.title("--claim-owner").code == 1

    def test_should_claim_the_window_when_the_first_claudes_startup_reset_finds_it_unclaimed(self):
        window = Window()
        window.release()

        window.title("--reset-counter", stdin='{"source":"startup"}')

        assert window.owner() == FIRST_PANE


class TestNonOwner:
    def test_should_leave_the_window_name_as_the_owner_set_it_when_a_non_owner_pane_sets_a_title(self):
        window, second = two_panes()
        window.title("owner-title")

        window.title("intruder-title", pane=second)

        assert window.name() == "owner-title"

    def test_should_exit_0_when_a_non_owner_pane_sets_a_title(self):
        window, second = two_panes()
        window.title("owner-title")

        assert window.title("intruder-title", pane=second).code == 0

    def test_should_say_on_stderr_that_the_title_was_refused_when_a_non_owner_pane_sets_a_title(self):
        window, second = two_panes()
        window.title("owner-title")

        assert "title refused" in window.title("intruder-title", pane=second).err

    def test_should_change_nothing_and_print_nothing_when_a_non_owner_pane_resets_the_counter(self):
        window, second = owner_window_with_a_second_pane()
        name_before, options_before = window.name(), window.tmux.pane_options_listing()

        result = window.title("--reset-counter", pane=second, stdin='{"source":"startup"}')

        assert (result.code, result.out + result.err, window.name(), window.tmux.pane_options_listing()) == (
            0, "", name_before, options_before)

    @pytest.mark.parametrize("bump", ["--bump-counter", "--bump-subagent-counter"])
    def test_should_change_nothing_and_print_nothing_when_a_non_owner_pane_bumps_a_counter(self, bump):
        window, second = owner_window_with_a_second_pane()
        name_before, options_before = window.name(), window.tmux.pane_options_listing()

        result = window.title(bump, pane=second)

        assert (result.code, result.out + result.err, window.name(), window.tmux.pane_options_listing()) == (
            0, "", name_before, options_before)

    def test_should_exit_0_when_a_pane_sets_a_first_title_on_a_window_nobody_owns(self):
        window = renamed("zsh")
        window.release()

        assert window.title("first-title").code == 0

    def test_should_leave_the_window_name_unchanged_when_a_pane_sets_a_first_title_on_a_window_nobody_owns(self):
        window = renamed("zsh")
        window.release()

        window.title("first-title")

        assert window.name() == "zsh"

    def test_should_leave_the_window_name_unchanged_when_counters_are_bumped_on_a_window_nobody_owns(self):
        window = titled("before-release")
        window.release()

        window.title("--bump-counter")
        window.title("--bump-subagent-counter")

        assert window.name() == "before-release"

    def test_should_report_not_owner_with_exit_1_when_nobody_owns_the_window(self):
        window = titled("before-release")
        window.release()

        assert window.title("--is-owner").code == 1

    def test_should_report_owner_with_exit_0_for_the_pane_holding_the_title(self):
        assert Window().title("--is-owner").code == 0


class TestRelease:
    @pytest.mark.parametrize("reason", ["other", "logout", "prompt_input_exit"])
    def test_should_release_the_window_title_when_the_owning_session_ends_with_a_reason_that_ends_the_process(
            self, reason):
        window = Window()

        release(window, reason)

        assert window.owner() == ""

    @pytest.mark.parametrize("reason", ["clear", "resume", ""])
    def test_should_keep_the_window_title_when_the_owning_session_ends_with_a_reason_the_same_process_survives(
            self, reason):
        window = Window()

        release(window, reason)

        assert window.owner() == FIRST_PANE

    @pytest.mark.parametrize("stdin", ["", "not json", '{"reason": null}', '["other"]', '{"reason": 7}'])
    def test_should_keep_the_window_title_when_session_end_stdin_names_no_reason(self, stdin):
        window = Window()

        window.title("--release-owner", stdin=stdin)

        assert window.owner() == FIRST_PANE

    def test_should_exit_0_when_a_non_owner_panes_session_ends(self):
        window, second = two_panes()

        assert release(window, "other", pane=second).code == 0

    def test_should_keep_the_owners_claim_when_a_non_owner_panes_session_ends(self):
        window, second = two_panes()

        release(window, "other", pane=second)

        assert window.owner() == FIRST_PANE


class TestHeadless:
    def test_should_keep_the_owner_when_a_nested_sdk_cli_session_ends_with_reason_other(self):
        window = Window()

        release(window, "other", entrypoint=HEADLESS)

        assert window.owner() == FIRST_PANE

    def headless_reset_and_bumps(self):
        window = titled("auth-fix", "--bump-counter", "db-store")
        before = (window.name(), window.option(ROOT_OPTION))
        window.title("--reset-counter", env=window.env(entrypoint=HEADLESS))
        window.title("--bump-counter", env=window.env(entrypoint=HEADLESS))
        window.title("--bump-subagent-counter", env=window.env(entrypoint=HEADLESS))
        return window, before

    def test_should_leave_the_window_name_unchanged_when_a_nested_sdk_cli_session_resets_or_bumps(self):
        window, (name_before, _root_before) = self.headless_reset_and_bumps()

        assert window.name() == name_before

    def test_should_leave_the_frozen_root_unchanged_when_a_nested_sdk_cli_session_resets(self):
        window, (_name_before, root_before) = self.headless_reset_and_bumps()

        assert window.option(ROOT_OPTION) == root_before

    def test_should_leave_the_spent_first_title_flag_set_when_a_nested_sdk_cli_session_resets(self):
        window, _before = self.headless_reset_and_bumps()

        assert window.option(FIRST_TITLE_OPTION) != ""

    def test_should_still_reset_the_window_to_the_bare_label_for_an_entrypoint_of_cli(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        window.title("--reset-counter", env=window.env(entrypoint="cli"))

        assert window.name() == "db-store"

    def test_should_still_release_the_owner_for_an_entrypoint_of_cli(self):
        window = titled("auth-fix", "--bump-counter", "db-store")

        release(window, "other", entrypoint="cli")

        assert window.owner() == ""

    def test_should_treat_a_session_with_no_entrypoint_as_interactive(self):
        window = Window()

        release(window, "other", entrypoint=None)

        assert window.owner() == ""
