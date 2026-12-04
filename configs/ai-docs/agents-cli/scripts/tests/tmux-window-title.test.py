"""tmux-window-title's command line: argument misuse, --help, the
no-tmux guard, and the entry script run as a child process against
a tmux stub on PATH.

Usage:
  ./run-tests.py <this file>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmux_window_title_support import LAST_OPTION, Window, run_title_script, titled

NO_TMUX = {"PATH": "/usr/bin:/bin"}


class TestMisuse:
    def test_should_exit_1_when_the_title_sanitizes_to_nothing(self):
        assert Window().title("///").code == 1

    def test_should_say_the_title_is_empty_after_sanitizing(self):
        assert "empty after sanitizing" in Window().title("///").err

    def test_should_exit_1_when_no_title_is_given(self):
        assert Window().title().code == 1

    def test_should_point_at_help_when_no_title_is_given(self):
        assert "missing <title>" in Window().title().err

    def test_should_exit_1_when_the_title_argument_is_empty(self):
        assert Window().title("").code == 1

    def test_should_exit_0_without_touching_tmux_outside_a_tmux_session(self):
        window = Window()

        result = window.title("auth-fix", env=NO_TMUX)

        assert (result.code, window.name()) == (0, "cat")

    def test_should_exit_0_when_tmux_is_set_but_the_pane_is_not(self):
        window = Window()

        result = window.title("auth-fix", env={"TMUX": "/private/fake-tmux/default,0,0"})

        assert (result.code, window.name()) == (0, "cat")


class TestHelp:
    def test_should_print_the_usage_with_the_root_anchor_section_outside_tmux(self):
        result = Window().title("--help", env=NO_TMUX)

        assert (result.code, "Root anchor:" in result.out) == (0, True)

    def test_should_accept_the_short_help_flag(self):
        assert "Root anchor:" in Window().title("-h", env=NO_TMUX).out

    def test_should_name_the_python_entry_script_in_the_usage(self):
        assert "tmux-window-title.py" in Window().title("--help", env=NO_TMUX).out


class TestEntryScript:
    def test_should_rename_the_window_through_the_tmux_on_path(self, tmp_path):
        window = Window()

        result, _log = run_title_script(tmp_path, window, "auth-fix")

        assert (result.code, window.name()) == (0, "auth-fix")

    def test_should_turn_automatic_rename_off_before_renaming_the_window(self, tmp_path):
        window = Window()

        _result, log = run_title_script(tmp_path, window, "auth-fix")

        assert ["set-window-option", "-t", "%0", "automatic-rename", "off"] in log

    def test_should_escape_a_trailing_semicolon_so_tmux_keeps_it_in_the_name(self, tmp_path):
        window = Window()

        run_title_script(tmp_path, window, "foo;")

        assert (window.name(), window.option(LAST_OPTION)) == ("foo;", "foo;")

    def test_should_read_the_session_start_source_from_stdin(self, tmp_path):
        window = titled("auth-fix", "--bump-counter", "db-store")

        result, _log = run_title_script(tmp_path, window, "--reset-counter", stdin='{"source":"clear"}')

        assert (result.code, window.name()) == (0, "db-store")

    def test_should_print_the_root_note_on_stdout_of_the_child_process(self, tmp_path):
        window = Window()
        window.rename("zsh")

        result, _log = run_title_script(tmp_path, window, "--bump-counter")

        assert "session goal" in result.out

    def test_should_exit_0_without_calling_tmux_when_the_child_runs_outside_tmux(self, tmp_path):
        window = Window()

        result, log = run_title_script(
            tmp_path, window, "auth-fix", env_overrides={"TMUX": None, "TMUX_PANE": None})

        assert (result.code, log) == (0, [])

    def test_should_pass_a_non_ascii_title_through_to_tmux(self, tmp_path):
        window = Window()

        result, _log = run_title_script(tmp_path, window, "café")

        assert (result.code, window.name()) == (0, "café")

    def test_should_refuse_a_title_with_exit_0_and_leave_the_window_alone_when_the_callers_pane_is_gone(
            self, tmp_path):
        window = Window()

        result, _log = run_title_script(tmp_path, window, "auth-fix", env_overrides={"TMUX_PANE": "%9"})

        assert (result.code, "title refused" in result.err, window.name()) == (0, True, "cat")
