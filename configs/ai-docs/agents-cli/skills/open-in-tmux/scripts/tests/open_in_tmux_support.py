"""A recording tmux stub and runners for the open-in-tmux and
diffview-in-tmux suites.

The stub sits first on PATH and only appends its argv to a log,
so no test can reach a real tmux server or a live session.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from child_process_env import with_coverage_collector_variables

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts/tests"))

from shell_stub import link_executable

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
OPEN_IN_TMUX = SCRIPTS_DIR / "open-in-tmux.py"
DIFFVIEW_IN_TMUX = SCRIPTS_DIR / "diffview-in-tmux.py"

PANE_OPENED_REMINDER = (
    "Pane opened. Wait for the user's next message before any further action."
    " If they signal they edited the file, re-read it and diff-summarize the changes.\n"
)

TMUX_STUB = f"""#!{sys.executable}
import json, os, sys
with open(os.environ["TMUX_STUB_LOG"], "a", encoding="utf-8", errors="surrogateescape") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
failure = os.environ.get("TMUX_STUB_FAILURE")
if failure:
    sys.stderr.write(failure + "\\n")
    sys.exit(int(os.environ.get("TMUX_STUB_EXIT", "1")))
"""


class TmuxStub:
    """A fake `tmux` on PATH that records each call's argv."""

    def __init__(self, root):
        self.bin_dir = root / "bin"
        self.bin_dir.mkdir()
        self.log = root / "tmux-calls.jsonl"
        executable = self.bin_dir / "tmux"
        link_executable(executable, TMUX_STUB)

    def calls(self):
        if not self.log.exists():
            return []
        lines = self.log.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]


def child_env(*, home, stub, socket_dir):
    """An allowlisted child environment: the stub first on PATH,
    a private HOME, and no TMUX until a test sets one."""
    git_dir = os.path.dirname(shutil.which("git") or "/usr/bin/git")
    return with_coverage_collector_variables({
        "PATH": os.pathsep.join([str(stub.bin_dir), git_dir, "/usr/bin", "/bin"]),
        "HOME": str(home),
        "TMUX_STUB_LOG": str(stub.log),
        "TMUX_TMPDIR": str(socket_dir),
    })


def inside_tmux(env, *, socket_dir, pane="%7"):
    """env plus a fake TMUX value pointing at a socket that does
    not exist, and TMUX_PANE when pane is not None."""
    inside = dict(env, TMUX=f"{socket_dir}/default,4242,0")
    if pane is not None:
        inside["TMUX_PANE"] = pane
    return inside


def run_script(script, *arguments, env, cwd):
    return subprocess.run(
        [sys.executable, str(script), *arguments],
        env=env, cwd=cwd, capture_output=True, text=True, timeout=30, check=False,
    )
