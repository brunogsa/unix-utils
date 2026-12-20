"""open-in-tmux.py: run a shell command in a new tmux split,
window, or an existing pane, through a recording tmux stub."""

import pytest
from open_in_tmux_support import OPEN_IN_TMUX, PANE_OPENED_REMINDER, inside_tmux, run_python_cli, run_script


def run_open(*arguments, env, cwd):
    return run_script(OPEN_IN_TMUX, *arguments, env=env, cwd=cwd)


class TestHappy:
    @pytest.mark.parametrize("mode, split_flag", [("vertical", "-h"), ("horizontal", "-v")])
    def test_split_opens_beside_the_callers_own_pane_in_its_directory(self, session, mode, split_flag):
        result = run_python_cli(OPEN_IN_TMUX, mode, "nvim +42 src/auth.ts", env=session.env, cwd=session.cwd)

        assert result.returncode == 0
        assert result.stdout == PANE_OPENED_REMINDER
        assert session.tmux.calls() == [
            ["split-window", split_flag, "-t", "%7", "-c", str(session.cwd), "nvim +42 src/auth.ts"],
        ]

    def test_split_targets_the_active_pane_when_the_callers_pane_is_unknown(
            self, env, tmux, socket_dir, tmp_path):
        result = run_open("vertical", "tail -f /tmp/build.log",
                          env=inside_tmux(env, socket_dir=socket_dir, pane=None), cwd=tmp_path)

        assert result.returncode == 0
        assert tmux.calls() == [["split-window", "-h", "-c", str(tmp_path), "tail -f /tmp/build.log"]]

    def test_window_mode_opens_a_new_window_in_the_callers_directory(
            self, env, tmux, socket_dir, tmp_path):
        result = run_python_cli(OPEN_IN_TMUX, "window", "watch -n2 kubectl get pods",
                                env=inside_tmux(env, socket_dir=socket_dir), cwd=tmp_path)

        assert result.returncode == 0
        assert result.stdout == PANE_OPENED_REMINDER
        assert tmux.calls() == [["new-window", "-c", str(tmp_path), "watch -n2 kubectl get pods"]]

    def test_pane_mode_types_the_command_into_that_pane_and_presses_enter(
            self, env, tmux, socket_dir, tmp_path):
        result = run_python_cli(OPEN_IN_TMUX, "pane:2", "tail -f /tmp/output.txt",
                                env=inside_tmux(env, socket_dir=socket_dir), cwd=tmp_path)

        assert result.returncode == 0
        assert result.stdout == PANE_OPENED_REMINDER
        assert tmux.calls() == [["send-keys", "-t", "2", "tail -f /tmp/output.txt", "Enter"]]

    def test_command_words_given_as_separate_arguments_join_into_one_command(
            self, env, tmux, socket_dir, tmp_path):
        result = run_python_cli(OPEN_IN_TMUX, "window", "tail", "-f", "/tmp/build.log",
                                env=inside_tmux(env, socket_dir=socket_dir), cwd=tmp_path)

        assert result.returncode == 0
        assert tmux.calls() == [["new-window", "-c", str(tmp_path), "tail -f /tmp/build.log"]]

    def test_new_pane_starts_in_the_symlinked_directory_the_caller_sees(
            self, env, tmux, socket_dir, tmp_path):
        real_dir = tmp_path / "real-project"
        real_dir.mkdir()
        linked_dir = tmp_path / "linked-project"
        linked_dir.symlink_to(real_dir)
        caller_env = dict(inside_tmux(env, socket_dir=socket_dir), PWD=str(linked_dir))

        result = run_open("window", "nvim README.md", env=caller_env, cwd=linked_dir)

        assert result.returncode == 0
        assert tmux.calls() == [["new-window", "-c", str(linked_dir), "nvim README.md"]]

    def test_dry_run_prints_the_tmux_command_instead_of_running_it(
            self, env, tmux, socket_dir, tmp_path):
        dry_env = dict(inside_tmux(env, socket_dir=socket_dir, pane="%7"), TMUX_DRY_RUN="1")

        result = run_open("vertical", "nvim +42 src/auth.ts", env=dry_env, cwd=tmp_path)

        assert result.returncode == 0
        assert result.stdout == f"tmux split-window -h -t %7 -c {tmp_path} nvim +42 src/auth.ts\n"
        assert tmux.calls() == []

    @pytest.mark.parametrize("flag", ["--help", "-h"])
    def test_help_prints_usage_on_stdout_and_exits_zero(self, env, tmp_path, flag):
        result = run_python_cli(OPEN_IN_TMUX, flag, env=env, cwd=tmp_path)

        assert result.returncode == 0
        assert result.stderr == ""
        assert "Usage:\n  open-in-tmux.py <mode> <command>\n" in result.stdout


class TestOutsideTmux:
    def test_prints_the_command_for_the_user_and_exits_two_without_calling_tmux(
            self, env, tmux, tmp_path):
        result = run_open("vertical", "nvim +42 src/auth.ts", env=env, cwd=tmp_path)

        assert result.returncode == 2
        assert result.stdout == "nvim +42 src/auth.ts\n"
        assert result.stderr == "Warning: not inside a tmux session - cannot open a pane.\n"
        assert tmux.calls() == []


class TestFailure:
    @pytest.mark.parametrize("arguments, message", [
        ((), "Missing <mode>."),
        (("vertical",), "Missing <command>."),
        (("sideways", "nvim"), "Invalid mode: 'sideways'. Expected vertical | horizontal | window | pane:<N>."),
        (("pane:two", "nvim"), "Invalid pane number in 'pane:two'. Expected pane:<digit>."),
        (("pane:", "nvim"), "Invalid pane number in 'pane:'. Expected pane:<digit>."),
    ])
    def test_bad_usage_exits_one_naming_the_problem_without_calling_tmux(self, session, arguments, message):
        result = run_open(*arguments, env=session.env, cwd=session.cwd)

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == f"Error: {message}\nTry --help for usage.\n"
        assert session.tmux.calls() == []

    def test_tmux_failure_passes_its_exit_code_through_without_the_reminder(
            self, env, tmux, socket_dir, tmp_path):
        failing_env = dict(inside_tmux(env, socket_dir=socket_dir),
                           TMUX_STUB_FAILURE="can't find pane: %7", TMUX_STUB_EXIT="1")

        result = run_open("vertical", "nvim", env=failing_env, cwd=tmp_path)

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "can't find pane: %7\n"
