"""Fakes for the lateral-session suite: a tmux stub that records
each call and runs a new window's command in a plain shell, and
claude/codex stubs that record how they were started.

The stubs sit first on PATH, so no test reaches a real tmux
server, a live session, or a real agent CLI.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from child_process_env import with_coverage_collector_variables

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
LATERAL_SESSION = SKILL_DIR / "scripts" / "lateral-session.py"
REFUSAL_PREFIX = "lateral-session: refused"

TMUX_STUB = f"""#!{sys.executable}
import json, os, subprocess, sys
arguments = sys.argv[1:]
with open(os.environ["TMUX_STUB_LOG"], "a", encoding="utf-8", errors="surrogateescape") as log:
    log.write(json.dumps(arguments) + "\\n")
failure = os.environ.get("TMUX_STUB_FAILURE")
if failure:
    sys.stderr.write(failure + "\\n")
    sys.exit(1)
if arguments[:1] == ["new-window"]:
    directory, window_env, rest = None, {{}}, arguments[1:]
    while rest[:1] in (["-c"], ["-e"]):
        flag, value, rest = rest[0], rest[1], rest[2:]
        if flag == "-c":
            directory = value
        else:
            name, _, setting = value.partition("=")
            window_env[name] = setting
    subprocess.run(["/bin/sh", "-c", rest[-1]], cwd=directory,
                   env={{**os.environ, **window_env}}, check=False)
"""

# A /bin/sh stub, as the old Bash suite used: on this macOS host
# a Python stub started with a multi-line argument of a few KB
# was killed with SIGKILL before it ran, losing the record.
AGENT_STUB = """#!/bin/sh
record="$AGENT_STUB_DIR/$(basename "$0")"
pwd -P > "$record.cwd"
printf '%s\\0' "$@" > "$record.argv"
if [ -n "${AGENT_STUB_WATCHED_FILE-}" ]; then
  if [ -f "$AGENT_STUB_WATCHED_FILE" ]; then
    cp "$AGENT_STUB_WATCHED_FILE" "$record.watched"
  else
    : > "$record.watched-missing"
  fi
fi
"""


def write_executable(path, text):
    path.write_text(text)
    path.chmod(0o755)


class Fakes:
    """The tmux, claude and codex stubs, plus where they
    record."""

    def __init__(self, root):
        self.bin_dir = root / "bin"
        self.agent_dir = root / "agent-starts"
        self.bin_dir.mkdir()
        self.agent_dir.mkdir()
        self.tmux_log = root / "tmux-calls.jsonl"
        write_executable(self.bin_dir / "tmux", TMUX_STUB)
        write_executable(self.bin_dir / "claude", AGENT_STUB)
        write_executable(self.bin_dir / "codex", AGENT_STUB)

    def tmux_calls(self):
        if not self.tmux_log.exists():
            return []
        lines = self.tmux_log.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def agent_start(self, name):
        """How the claude or codex stub was started, or None
        when it never started."""
        record = self.agent_dir / name
        argv_file = record.with_name(f"{name}.argv")
        if not argv_file.exists():
            return None
        argv = argv_file.read_bytes().decode("utf-8", "surrogateescape").split("\0")[:-1]
        start = {"cwd": record.with_name(f"{name}.cwd").read_text(encoding="utf-8").rstrip("\n"), "argv": argv}
        watched = record.with_name(f"{name}.watched")
        if watched.exists():
            start["watched_file"] = watched.read_text(encoding="utf-8")
        elif record.with_name(f"{name}.watched-missing").exists():
            start["watched_file"] = None
        return start


def child_env(*, home, fakes, socket_dir, nested_dir):
    """An allowlisted child environment with no TMUX and no
    agent vendor marker; tests add what each case needs."""
    return with_coverage_collector_variables({
        "PATH": os.pathsep.join([str(fakes.bin_dir), "/usr/bin", "/bin"]),
        "HOME": str(home),
        "TMUX_STUB_LOG": str(fakes.tmux_log),
        "AGENT_STUB_DIR": str(fakes.agent_dir),
        "TMUX_TMPDIR": str(socket_dir),
        "AGENT_CLI_NESTED_DIR": str(nested_dir),
    })


def run_lateral(*arguments, env, script=LATERAL_SESSION, timeout=30):
    return subprocess.run(
        [sys.executable, str(script), *arguments],
        env=env, capture_output=True, text=True, timeout=timeout, check=False,
    )


def refusal_lines(stderr):
    return [line for line in stderr.splitlines() if line.startswith(REFUSAL_PREFIX)]
