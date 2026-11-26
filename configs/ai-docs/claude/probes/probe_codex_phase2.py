"""Live probes of Codex phase-2 behavior, run on demand.

Each probe drives a real Codex session through
scripts/run-tmux-prompt.py. The file name matches no
pytest.ini pattern, so a plain test run never starts Codex;
a human-attended session runs it by naming the file.

Why live: Codex's subagent cap is enforced inside Codex, so
only a real session can show it holds.

Concurrency is measured from timestamp files that the probe's
own subagents write into a temp dir the probe owns. That keeps
the probe off ~/.codex, which holds credentials.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest

RUN_TMUX_PROMPT = (Path(__file__).resolve().parent.parent
                   / "scripts" / "run-tmux-prompt.py")

MAX_CONCURRENT_SUBAGENTS = 16
SPAWNED_SUBAGENTS = MAX_CONCURRENT_SUBAGENTS + 1
SUBAGENT_HOLD_SECONDS = 20
CODEX_STARTUP_SECONDS = 10
SESSION_TIMEOUT_SECONDS = 600

WORKER_SOURCE = """\
import sys, time
from pathlib import Path

run_dir, index, hold = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3])
(run_dir / f"start-{index}").write_text(str(time.time()))
time.sleep(hold)
(run_dir / f"end-{index}").write_text(str(time.time()))
"""


def read_stamps(run_dir, kind):
    """Map subagent index to its start or end time."""
    return {path.name.split("-", 1)[1]: float(path.read_text())
            for path in run_dir.glob(f"{kind}-*")}


def peak_concurrency(starts, ends):
    """Most subagents whose start-end spans overlap at once."""
    events = [(t, 1) for t in starts.values()]
    events += [(t, -1) for t in ends.values()]
    running = peak = 0

    # An end sorts before a start at the same instant, so a
    # tie never counts as overlap.
    for _, change in sorted(events):
        running += change
        peak = max(peak, running)
    return peak


def open_codex_window(work_dir):
    """Start codex in a detached window; return its pane id."""
    result = subprocess.run(
        ["tmux", "new-window", "-d", "-P", "-F", "#{pane_id}",
         "-c", str(work_dir), "codex"],
        check=True, capture_output=True, text=True)
    return result.stdout.strip()


@pytest.mark.skipif(shutil.which("codex") is None,
                    reason="codex binary is not on PATH")
@pytest.mark.skipif(not os.environ.get("TMUX"),
                    reason="not inside tmux; the probe needs a pane")
def test_should_run_at_most_16_subagents_at_once_when_17_are_spawned():
    run_dir = Path(tempfile.mkdtemp(prefix="probe-codex-subagents-"))
    (run_dir / "worker.py").write_text(WORKER_SOURCE)

    # The prompt never contains the marker verbatim, so the
    # echoed prompt cannot end the wait early.
    nonce = uuid.uuid4().hex[:8]
    marker = f"DONE_{nonce}"
    prompt = (
        f"Spawn exactly {SPAWNED_SUBAGENTS} subagents at the same "
        f"time, numbered 1 to {SPAWNED_SUBAGENTS}. Subagent N runs "
        f"only this shell command: python3 {run_dir}/worker.py "
        f"{run_dir} N {SUBAGENT_HOLD_SECONDS}. Spawn a queued "
        "subagent as soon as a slot frees. When all have finished, "
        f"print the word DONE and the text {nonce} joined by an "
        "underscore, with no spaces.")
    pane = open_codex_window(run_dir)
    try:
        time.sleep(CODEX_STARTUP_SECONDS)
        result = subprocess.run(
            [sys.executable, str(RUN_TMUX_PROMPT), "--target", pane,
             "--marker", marker, "--timeout",
             str(SESSION_TIMEOUT_SECONDS), prompt],
            capture_output=True, text=True,
            timeout=SESSION_TIMEOUT_SECONDS + 60)
        assert result.returncode == 0, (
            f"no {marker} within {SESSION_TIMEOUT_SECONDS}s:\n"
            f"{result.stdout[-2000:]}")
        starts = read_stamps(run_dir, "start")
        ends = read_stamps(run_dir, "end")
        assert len(ends) == SPAWNED_SUBAGENTS, (
            f"{len(ends)} of {SPAWNED_SUBAGENTS} subagents finished")
        peak = peak_concurrency(starts, ends)
        assert peak <= MAX_CONCURRENT_SUBAGENTS, (
            f"peak concurrency {peak} exceeds "
            f"{MAX_CONCURRENT_SUBAGENTS}")
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        shutil.rmtree(run_dir, ignore_errors=True)
