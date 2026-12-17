"""Runs a hook from this directory's parent as a child process
against a fake tmux, for the post-tmux-*.test.py suites.

A `tmux` stub sits first on PATH, the environment is an
allowlist and HOME is private, so no real tmux server or user
file is reached.
"""

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = HOOKS_DIR.parent / "scripts"
sys.path.insert(0, str(HOOKS_DIR.parent))

from scripts.tests.fake_tmux import FIRST_PANE, FakeTmux, install_stub, load, read_log, save

SYSTEM_PATH = "/usr/bin:/bin"
FAKE_SOCKET = "/private/fake-tmux/default"
OWNER_OPTION = "@claude_title_owner"


@dataclass
class HookRun:
    code: int
    out: str
    err: str
    tmux_calls: list
    tmux: FakeTmux

    def directive(self):
        """The text the hook adds to the session's context, or
        "" when it printed nothing."""
        if not self.out:
            return ""
        return json.loads(self.out)["hookSpecificOutput"]["additionalContext"]


def in_tmux(pane=None, entrypoint: str | None = "cli"):
    """The variables a Claude started inside tmux carries;
    `pane` None leaves TMUX_PANE unset, as the Bash suites
    did."""
    env = {"TMUX": f"{FAKE_SOCKET},1234,0", "CLAUDE_CODE_ENTRYPOINT": entrypoint}
    if pane is not None:
        env["TMUX_PANE"] = pane
    return env


def hook_runner(hook_name):
    """A runner for hooks/<hook_name>."""

    def run_hook(tmp_path, *arguments, stdin="{}", tmux=None, env=None):
        """Run the hook with `env` over the allowlisted base,
        where a PATH in `env` replaces the stub's; `tmux` is the
        fake server the stub serves."""
        tmux = tmux if tmux is not None else FakeTmux()
        state_path, log_path = tmp_path / "tmux-state.json", tmp_path / "tmux-calls.jsonl"
        log_path.unlink(missing_ok=True)
        stub_env = install_stub(tmp_path / "bin", state_path, log_path)
        save(tmux, state_path)
        home = tmp_path / "home"
        home.mkdir(exist_ok=True)
        base = {"PATH": f"{tmp_path / 'bin'}:{SYSTEM_PATH}", "HOME": str(home), **stub_env}
        merged = {key: value for key, value in {**base, **(env or {})}.items() if value is not None}
        completed = subprocess.run(
            [sys.executable, str(HOOKS_DIR / hook_name), *arguments],
            input=stdin, capture_output=True, text=True, env=merged, timeout=60, check=False,
        )
        return HookRun(completed.returncode, completed.stdout, completed.stderr, read_log(log_path), load(state_path))

    return run_hook


def window_with_two_panes():
    """A fake window holding the first pane and a split beside
    it; returns the server and the split's pane id."""
    tmux = FakeTmux()
    return tmux, tmux.split(FIRST_PANE)
