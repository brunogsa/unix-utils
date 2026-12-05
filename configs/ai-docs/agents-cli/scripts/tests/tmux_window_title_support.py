"""Runs tmux-window-title against a fake tmux window, for the
tmux-window-title*.test.py suites in this directory.

`Window.title` calls the package's entry point in-process with
the fake as its tmux client. `run_title_script` runs the real
entry script as a child process with a `tmux` stub first on
PATH, an allowlisted environment and a private HOME. Neither
reaches a real tmux server.
"""

import io
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(TESTS_DIR))

from fake_tmux import FIRST_PANE, FakeTmux, install_stub, load, read_log, save
from tmux_window_title import cli

TITLE_SCRIPT = SCRIPTS_DIR / "tmux-window-title.py"
OWNER_OPTION = "@claude_title_owner"
ROOT_OPTION = "@claude_root_title"
LAST_OPTION = "@claude_last_title"
FIRST_TITLE_OPTION = "@claude_first_title_used"
PREV_NAME_OPTION = "@claude_prev_window_name"
PREV_AUTO_RENAME_OPTION = "@claude_prev_auto_rename"
SYSTEM_PATH = "/usr/bin:/bin"


@dataclass
class Result:
    code: int
    out: str
    err: str


def tmux_env(tmux, pane, entrypoint):
    """The variables a Claude pane inside tmux carries."""
    env = {"TMUX": f"{tmux.state['socket_path']},0,0", "TMUX_PANE": pane}
    if entrypoint is not None:
        env["CLAUDE_CODE_ENTRYPOINT"] = entrypoint
    return env


class Window:
    """A fake tmux window whose first pane is the Claude under
    test, already recorded as the owner of the window's
    title."""

    def __init__(self):
        self.tmux = FakeTmux()
        self.pane = FIRST_PANE
        self.tmux.set_window_option(OWNER_OPTION, FIRST_PANE)

    def env(self, pane=FIRST_PANE, entrypoint="cli"):
        """The variables a Claude in `pane` of this window
        carries."""
        return tmux_env(self.tmux, pane, entrypoint)

    def title(self, *arguments, pane=FIRST_PANE, stdin="", env=None):
        """Run tmux-window-title with `arguments` from `pane`,
        or with `env` when given."""
        out, err = io.StringIO(), io.StringIO()
        invocation = cli.Invocation(
            env=self.env(pane) if env is None else env,
            read_stdin=lambda: stdin,
            out=out,
            err=err,
            run_tmux=self.tmux.run,
        )
        code = cli.main(list(arguments), invocation)
        return Result(code, out.getvalue(), err.getvalue())

    def name(self):
        return self.tmux.window_name(self.pane)

    def rename(self, name):
        self.tmux.rename(name, self.pane)

    def option(self, name, pane=FIRST_PANE):
        return self.tmux.pane_option(name, pane)

    def set_option(self, name, value):
        self.tmux.set_pane_option(name, value, self.pane)

    def set_last_title(self, name):
        """Record `name` as the name the script itself last
        wrote."""
        self.set_option(LAST_OPTION, name)

    def seed_rooted(self, root, last_name):
        """The state the script leaves after a main
        compaction."""
        self.rename(last_name)
        self.set_option(PREV_NAME_OPTION, "zsh")
        self.set_option(ROOT_OPTION, root)
        self.set_last_title(last_name)

    def inject_counter(self, name):
        """Show `name` and record it as the script's own last
        title."""
        self.rename(name)
        self.set_last_title(name)

    def owner(self):
        return self.tmux.window_option(OWNER_OPTION, self.pane)

    def release(self):
        """Leave the window unclaimed, as when its owner
        exited."""
        self.tmux.unset_window_option(OWNER_OPTION, self.pane)


def titled(*steps):
    """A fresh owned window after running each step in turn: a
    title, or a mode flag such as --bump-counter."""
    window = Window()
    for step in steps:
        window.title(step)
    return window


def renamed(name):
    """A fresh owned window the user renamed to `name` by
    hand."""
    window = Window()
    window.rename(name)
    return window


def run_title_script(tmp_path, window, *arguments, stdin="", env_overrides=None):
    """Run the entry script as a child process against
    `window`'s fake tmux, then load the state the child left
    behind."""
    state_path, log_path = tmp_path / "tmux-state.json", tmp_path / "tmux-calls.jsonl"
    stub_env = install_stub(tmp_path / "bin", state_path, log_path)
    save(window.tmux, state_path)
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {
        "PATH": f"{tmp_path / 'bin'}:{SYSTEM_PATH}",
        "HOME": str(home),
        **stub_env,
        **tmux_env(window.tmux, window.pane, "cli"),
        **(env_overrides or {}),
    }
    env = {key: value for key, value in env.items() if value is not None}
    completed = subprocess.run(
        [sys.executable, str(TITLE_SCRIPT), *arguments],
        input=stdin, capture_output=True, text=True, env=env, timeout=60, check=False,
    )
    window.tmux = load(state_path)
    return Result(completed.returncode, completed.stdout, completed.stderr), read_log(log_path)
