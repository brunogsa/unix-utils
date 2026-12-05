"""pytest suite for post-tmux-attention-notification.py, the
hook that flags a Claude tmux window and tints its pane when
Claude waits or finishes.

Most cases call the hook's `main` in-process with a fake tmux
server, a fake player lookup and a recorder for the sound it
would start. The last group runs the entry script as a child
process with a `tmux` stub and a recording `afplay` stub as the
only commands on PATH. No real tmux server is reached and no
sound plays.
"""

import importlib.util
import io
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmux_hook_support import FIRST_PANE, HOOKS_DIR, FakeTmux, hook_runner, in_tmux

HOOK_FILE = "post-tmux-attention-notification.py"
run_hook = hook_runner(HOOK_FILE)
SPEC = importlib.util.spec_from_file_location("post_tmux_attention_notification", HOOKS_DIR / HOOK_FILE)
hook = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hook)

STATE_OPTION = "@claude_state"
PANE_STATE_OPTION = "@claude_pane_state"
PANE_STYLE_OPTION = "window-style"
NOTIFICATION_TINT = "bg=#653f1c"
DONE_TINT = "bg=#2a4a2e"
FIXED_NOW = "2026-12-04T06:06:16-03:00"
PERMISSION_PAYLOAD = '{"notification_type":"permission_prompt","session_id":"0b6c1d2e-4f5a"}'
IDLE_PAYLOAD = '{"notification_type":"idle_prompt","session_id":"0b6c1d2e-4f5a"}'
MACOS_PLAYER = "afplay"


@dataclass
class Outcome:
    code: int
    err: str
    sounds: list
    tmux: FakeTmux
    pane: str

    def window_state(self):
        return self.tmux.window_option(STATE_OPTION, self.pane)

    def tint(self):
        return self.tmux.pane_option(PANE_STYLE_OPTION, self.pane)

    def pane_state(self):
        return self.tmux.pane_option(PANE_STATE_OPTION, self.pane)


def watched_window():
    """A fresh server: its one window is active, its one pane is
    the active pane, and one client is attached."""
    return FakeTmux()


def background_window():
    """A server whose Claude window is not the one on screen."""
    tmux = FakeTmux()
    tmux.state["windows"]["@0"]["active"] = "0"
    return tmux


def with_clients(tmux, count):
    tmux.state["session_attached"] = count
    return tmux


@pytest.fixture
def notify(tmp_path):
    """The hook's main, writing its debug log under
    `tmp_path`."""

    def run(*arguments, tmux, stdin="", players=(MACOS_PLAYER,), env=None):
        """Run from the pane `env` names, the first pane of
        `tmux` by default; `players` are the sound commands
        found on PATH."""
        env = in_tmux(pane=FIRST_PANE) if env is None else env
        err, sounds = io.StringIO(), []

        def run_tmux(argv):
            code, out, stderr = tmux.run(argv)
            err.write(stderr)
            return code, out

        invocation = hook.Io(
            env=env,
            read_stdin=lambda: stdin,
            err=err,
            run_tmux=run_tmux,
            which=lambda name: f"/opt/fake-bin/{name}" if name in players else None,
            spawn=sounds.append,
            debug_log=tmp_path / "claude-tmux-hook.log",
            now=lambda: FIXED_NOW,
        )
        code = hook.main(list(arguments), invocation)
        return Outcome(code, err.getvalue(), sounds, tmux, env.get("TMUX_PANE"))

    return run


class TestArguments:
    @pytest.mark.parametrize("arguments", [[], ["busy"]])
    def test_should_refuse_any_state_other_than_notification_or_done(self, notify, arguments):
        outcome = notify(*arguments, tmux=background_window())

        assert outcome.code == 1
        state = arguments[0] if arguments else ""
        expected = f"post-tmux-attention-notification: invalid state '{state}' (expected: notification|done)\n"
        assert outcome.err == expected
        assert outcome.tmux.calls == []


class TestSkippedEvents:
    def test_should_skip_an_idle_reminder_that_claude_code_sends_after_every_turn(self, notify):
        outcome = notify("notification", tmux=background_window(), stdin=IDLE_PAYLOAD)

        assert outcome.code == 0
        assert outcome.tmux.calls == []
        assert outcome.sounds == []

    def test_should_still_flag_a_finished_turn_whose_event_reads_as_idle(self, notify):
        outcome = notify("done", tmux=background_window(), stdin=IDLE_PAYLOAD)

        assert outcome.window_state() == "done"

    def test_should_flag_a_notification_whose_event_is_not_json(self, notify):
        outcome = notify("notification", tmux=background_window(), stdin="permission needed")

        assert outcome.window_state() == "notification"

    @pytest.mark.parametrize("env", [{"TMUX_PANE": FIRST_PANE}, {"TMUX": f"{FakeTmux().state['socket_path']},1,0"}])
    def test_should_do_nothing_outside_tmux_or_without_a_pane(self, notify, env):
        outcome = notify("done", tmux=background_window(), env=env)

        assert outcome.code == 0
        assert outcome.tmux.calls == []
        assert outcome.sounds == []


class TestWindowNotOnScreen:
    def test_should_flag_the_window_tint_the_pane_and_sound_the_waiting_cue(self, notify):
        outcome = notify("notification", tmux=background_window(), stdin=PERMISSION_PAYLOAD)

        assert outcome.code == 0
        assert (outcome.window_state(), outcome.tint(), outcome.pane_state()) == (
            "notification", NOTIFICATION_TINT, "notification",
        )
        assert outcome.sounds == [["afplay", "/System/Library/Sounds/Tink.aiff"]]

    def test_should_tint_the_pane_green_and_sound_the_calm_cue_for_a_finished_turn(self, notify):
        outcome = notify("done", tmux=background_window())

        assert (outcome.window_state(), outcome.tint(), outcome.pane_state()) == ("done", DONE_TINT, "done")
        assert outcome.sounds == [["afplay", "/System/Library/Sounds/Purr.aiff"]]

    def test_should_treat_a_session_with_no_attached_client_as_not_on_screen(self, notify):
        outcome = notify("done", tmux=with_clients(watched_window(), "0"))

        assert outcome.window_state() == "done"

    def test_should_treat_a_window_tmux_cannot_describe_as_not_on_screen(self, notify):
        tmux = background_window()
        tmux.state["windows"]["@0"]["active"] = "1"
        tmux.run = lambda argv, real=tmux.run: (1, "", "no server running\n") if argv[0] == "display-message" else real(argv)

        outcome = notify("done", tmux=tmux)

        assert outcome.window_state() == "done"


class TestWindowOnScreen:
    def test_should_leave_the_pane_the_user_is_looking_at_untouched_and_silent(self, notify):
        outcome = notify("done", tmux=watched_window())

        assert (outcome.window_state(), outcome.tint(), outcome.pane_state()) == ("", "", "")
        assert outcome.sounds == []

    def test_should_tint_an_unfocused_split_but_leave_the_window_icon_and_sound_alone(self, notify):
        tmux = watched_window()
        split = tmux.split(FIRST_PANE)

        outcome = notify("notification", tmux=tmux, env=in_tmux(pane=split), stdin=PERMISSION_PAYLOAD)

        assert (outcome.window_state(), outcome.tint(), outcome.pane_state()) == (
            "", NOTIFICATION_TINT, "notification",
        )
        assert outcome.sounds == []

    def test_should_treat_a_session_shared_by_two_clients_as_not_on_screen_by_default(self, notify):
        outcome = notify("notification", tmux=with_clients(watched_window(), "2"))

        assert outcome.window_state() == "notification"


class TestPaneAttention:
    def test_should_sound_the_waiting_cue_for_an_unfocused_split_in_the_window_on_screen(self, notify):
        tmux = watched_window()
        split = tmux.split(FIRST_PANE)

        outcome = notify("notification", "--pane-attention", tmux=tmux, env=in_tmux(pane=split))

        assert outcome.window_state() == ""
        assert outcome.sounds == [["afplay", "/System/Library/Sounds/Tink.aiff"]]

    def test_should_sound_the_waiting_cue_while_another_window_is_on_screen(self, notify):
        outcome = notify("notification", "--pane-attention", tmux=background_window())

        assert outcome.sounds == [["afplay", "/System/Library/Sounds/Tink.aiff"]]

    def test_should_count_any_number_of_attached_clients_as_viewing_while_waiting(self, notify):
        outcome = notify("notification", "--pane-attention", tmux=with_clients(watched_window(), "2"))

        assert (outcome.window_state(), outcome.tint()) == ("", "")
        assert outcome.sounds == []

    def test_should_keep_the_window_rules_for_a_finished_turn(self, notify):
        tmux = watched_window()
        split = tmux.split(FIRST_PANE)

        outcome = notify("done", "--pane-attention", tmux=tmux, env=in_tmux(pane=split))

        assert outcome.tint() == DONE_TINT
        assert outcome.sounds == []


class TestSoundPlayer:
    def test_should_play_the_freedesktop_theme_sound_through_canberra_on_linux(self, notify):
        outcome = notify("done", tmux=background_window(), players=("canberra-gtk-play", "paplay"))

        assert outcome.sounds == [["canberra-gtk-play", "-i", "complete"]]

    def test_should_fall_back_to_paplay_with_the_freedesktop_sound_file(self, notify):
        outcome = notify("notification", tmux=background_window(), players=("paplay",))

        assert outcome.sounds == [["paplay", "/usr/share/sounds/freedesktop/stereo/message.oga"]]

    def test_should_still_flag_the_window_when_no_sound_player_is_installed(self, notify):
        outcome = notify("done", tmux=background_window(), players=())

        assert (outcome.code, outcome.window_state(), outcome.sounds) == (0, "done", [])


class TestTmuxFailure:
    def test_should_stop_with_tmuxs_exit_code_when_the_pane_is_gone(self, notify):
        outcome = notify("done", tmux=background_window(), env=in_tmux(pane="%9"))

        assert outcome.code == 1
        assert outcome.err == "can't find pane: %9\n"
        assert outcome.sounds == []


class TestDebugLog:
    def test_should_append_the_raw_event_with_its_state_when_debugging_is_on(self, notify, tmp_path):
        env = {**in_tmux(pane=FIRST_PANE), "CLAUDE_TMUX_HOOK_DEBUG": "1"}

        notify("notification", tmux=background_window(), stdin=PERMISSION_PAYLOAD + "\n\n", env=env)
        notify("done", tmux=background_window(), stdin=IDLE_PAYLOAD, env=env)

        assert (tmp_path / "claude-tmux-hook.log").read_text() == (
            f"[{FIXED_NOW}] state=notification payload={PERMISSION_PAYLOAD}\n"
            f"[{FIXED_NOW}] state=done payload={IDLE_PAYLOAD}\n"
        )

    @pytest.mark.parametrize("debug, stdin", [("1", "\n"), ("", PERMISSION_PAYLOAD)])
    def test_should_log_nothing_without_an_event_or_with_debugging_off(self, notify, tmp_path, debug, stdin):
        env = {**in_tmux(pane=FIRST_PANE), "CLAUDE_TMUX_HOOK_DEBUG": debug}

        notify("notification", tmux=background_window(), stdin=stdin, env=env)

        assert not (tmp_path / "claude-tmux-hook.log").exists()


def install_recording_player(bin_dir, log_path):
    player = bin_dir / MACOS_PLAYER
    player.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{log_path}"\n')
    player.chmod(0o755)


def wait_for_file(path, seconds=10):
    deadline = time.monotonic() + seconds
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    return path.read_text() if path.exists() else ""


class TestEntryScript:
    def test_should_flag_the_window_and_start_the_sound_through_the_commands_on_path(self, tmp_path):
        bin_dir, sound_log = tmp_path / "bin", tmp_path / "sounds.log"
        bin_dir.mkdir()
        install_recording_player(bin_dir, sound_log)

        run = run_hook(
            tmp_path, "notification", stdin=PERMISSION_PAYLOAD,
            tmux=background_window(), env={**in_tmux(pane=FIRST_PANE), "PATH": str(bin_dir)},
        )

        assert (run.code, run.err) == (0, "")
        assert run.tmux.window_option(STATE_OPTION) == "notification"
        assert wait_for_file(sound_log) == "/System/Library/Sounds/Tink.aiff\n"

    def test_should_exit_127_naming_the_missing_tmux_command(self, tmp_path):
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        run = run_hook(tmp_path, "done", env={**in_tmux(pane=FIRST_PANE), "PATH": str(empty_dir)})

        assert run.code == 127
        assert "tmux: command not found" in run.err


class TerminalStdin(io.StringIO):
    def isatty(self):
        return True


class TestSystemAdapters:
    def test_should_carry_on_without_a_sound_when_the_player_cannot_be_started(self, tmp_path):
        missing_player = tmp_path / "removed-afplay"

        assert hook.spawn_detached([str(missing_player), "/System/Library/Sounds/Tink.aiff"]) is None

    @pytest.mark.parametrize("stdin", [None, TerminalStdin('{"notification_type":"permission_prompt"}')])
    def test_should_read_no_event_when_stdin_is_closed_or_a_terminal(self, monkeypatch, stdin):
        monkeypatch.setattr(sys, "stdin", stdin)

        assert hook.read_stdin() == ""
