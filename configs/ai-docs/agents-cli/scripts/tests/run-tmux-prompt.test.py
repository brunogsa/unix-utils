"""Tests for scripts/run-tmux-prompt.py, the helper that types a
prompt into a tmux pane, presses Enter, and waits for a marker.

`tmux` is faked at the subprocess boundary: a stub executable
placed first on PATH logs every call and replays scripted pane
captures, so no real tmux server is involved.

Usage:
  ./run-tests.py <this file>
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shell_stub import link_executable

SCRIPT = Path(__file__).resolve().parent.parent / "run-tmux-prompt.py"
PANE_TARGET = "codex-probe:0.0"
PROMPT = "Summarize 'README.md'; then run `ls -la` and reply DONE-4471"
MARKER = "DONE-4471"
KEY_ENTER_WAIT_SECONDS = 1

FAKE_TMUX = f"""#!{sys.executable}
import json, os, sys, time
from pathlib import Path

state = Path(os.environ["FAKE_TMUX_DIR"])
with open(state / "calls.jsonl", "a") as log:
    log.write(json.dumps({{"argv": sys.argv[1:], "at": time.time()}}) + "\\n")
if os.environ.get("FAKE_TMUX_FAILS"):
    sys.stderr.write("can't find pane: " + sys.argv[3] + "\\n")
    sys.exit(1)
if sys.argv[1] == "capture-pane":
    captures = json.loads((state / "captures.json").read_text())
    counter = state / "capture-count"
    index = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(index + 1))
    sys.stdout.write(captures[min(index, len(captures) - 1)])
"""


@pytest.fixture
def fake_tmux(tmp_path):
    """Install the stub tmux; return a runner for the script and
    a reader for the calls the stub logged."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "tmux"
    link_executable(stub, FAKE_TMUX)
    state = tmp_path / "state"
    state.mkdir()

    def run(captures, *extra_args, tmux_fails=False):
        (state / "captures.json").write_text(json.dumps(captures))
        env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_TMUX_DIR": str(state),
        }
        if tmux_fails:
            env["FAKE_TMUX_FAILS"] = "1"
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--target", PANE_TARGET,
             "--marker", MARKER, *extra_args, PROMPT],
            capture_output=True, text=True, env=env, timeout=30)

    def calls():
        lines = (state / "calls.jsonl").read_text().splitlines()
        return [json.loads(line) for line in lines]

    return run, calls


class TestHappyCases:
    def test_sends_prompt_as_literal_text_then_enter_as_separate_key(
            self, fake_tmux):
        run, calls = fake_tmux
        run([f"codex> {PROMPT}\ncodex> working\n{MARKER}\n"])
        sends = [c for c in calls() if c["argv"][0] == "send-keys"]

        assert [c["argv"] for c in sends] == [
            ["send-keys", "-t", PANE_TARGET, "-l", PROMPT],
            ["send-keys", "-t", PANE_TARGET, "Enter"],
        ]
        assert sends[1]["at"] - sends[0]["at"] >= KEY_ENTER_WAIT_SECONDS

    def test_returns_pane_text_once_marker_appears(self, fake_tmux):
        run, calls = fake_tmux
        still_working = "codex> thinking...\n"
        finished = (f"codex> {PROMPT}\ncodex> thinking...\n"
                    f"Answer ready: {MARKER}\n")
        result = run([still_working, still_working, finished],
                     "--poll-interval", "0.05")

        captures = [c["argv"] for c in calls()
                    if c["argv"][0] == "capture-pane"]
        assert result.returncode == 0
        assert result.stdout == finished
        assert len(captures) == 3
        assert captures[0] == [
            "capture-pane", "-p", "-S", "-", "-t", PANE_TARGET]


class TestEchoedPrompt:
    def test_returns_once_pane_shows_marker_one_more_time_than_prompt(
            self, fake_tmux):
        run, calls = fake_tmux
        echo_only = f"codex> {PROMPT}\ncodex> thinking...\n"
        answered = f"{echo_only}Answer ready: {MARKER}\n"
        result = run([echo_only, echo_only, answered],
                     "--poll-interval", "0.05")

        captures = [c for c in calls() if c["argv"][0] == "capture-pane"]
        assert result.returncode == 0
        assert result.stdout == answered
        assert len(captures) == 3


class TestFailureScenarios:
    def test_exits_2_naming_the_target_when_tmux_rejects_it(self, fake_tmux):
        run, _ = fake_tmux
        result = run(["unused"], tmux_fails=True)

        assert result.returncode == 2
        assert PANE_TARGET in result.stderr
        assert "Traceback" not in result.stderr

    def test_keeps_waiting_when_only_marker_in_pane_is_the_prompts_own(
            self, fake_tmux):
        run, _ = fake_tmux
        echo_only = f"codex> {PROMPT}\ncodex> thinking...\n"
        result = run([echo_only], "--timeout", "0.5",
                     "--poll-interval", "0.05")

        assert result.returncode == 1
        assert result.stdout == echo_only

    def test_exits_non_zero_with_last_pane_text_when_marker_never_appears(
            self, fake_tmux):
        run, _ = fake_tmux
        last_screen = "codex> still thinking about the request\n"
        result = run(["codex> starting\n", last_screen],
                     "--timeout", "0.5", "--poll-interval", "0.05")

        assert result.returncode != 0
        assert result.stdout == last_screen
