"""Charge an injected defect to the skill run that wrote the
lines its fix changed.

Importable module, not a CLI. A fix is a commit. Its diff
against its parent names the old lines it changed; `git blame
-M` at the parent names the commits that wrote them; each
commit's `Claude-Run: <skill> <run-id>` trailer names the run.
A run that raised the finding or made the fix is never charged
for lines it did not write.

Each run, or bucket, is charged once per fix.
"""
import re
import subprocess
from collections import Counter, namedtuple

RUN_TRAILER_KEY = "Claude-Run"
NO_SKILL_RUN = "no skill run"

RunKey = namedtuple("RunKey", "skill run_id")
FixedHunk = namedtuple("FixedHunk", "old_path old_start old_count")

BLAME_SHA_LINE = re.compile(r"^([0-9a-f]{40}) \d+ \d+", re.M)
HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+")


def run_git(repo_root, *args):
    return subprocess.run(
        ["git", *args], cwd=repo_root, capture_output=True,
        text=True, check=True).stdout


def read_run(repo_root, sha):
    """The run whose trailer the commit carries, or NO_SKILL_RUN
    for a commit made outside any skill run."""
    trailer_format = f"%(trailers:key={RUN_TRAILER_KEY},valueonly,unfold)"
    value = run_git(repo_root, "log", "-1", f"--format={trailer_format}",
                    sha).split()
    if len(value) != 2:
        return NO_SKILL_RUN
    return RunKey(*value)


def read_hunks(repo_root, fix):
    """The fix's hunks, each with the old file's path and the
    old lines it replaces. A new file has no old path."""
    diff = run_git(repo_root, "-c", "core.quotepath=off", "diff",
                   "-U0", "--no-color", f"{fix}^", fix)
    hunks = []
    old_path = None
    in_file_header = False
    for line in diff.splitlines():
        header = HUNK_HEADER.match(line)
        if line.startswith("diff --git "):
            in_file_header = True
        elif in_file_header and line.startswith("--- "):
            old_path = None if line == "--- /dev/null" else line[6:]
        elif header:
            in_file_header = False
            count = 1 if header.group(2) is None else int(header.group(2))
            hunks.append(FixedHunk(old_path, int(header.group(1)), count))
    return hunks


def read_writers(repo_root, revision, path, first, last):
    """The runs that wrote lines `first` to `last`."""
    blame = run_git(repo_root, "blame", "-M", "--porcelain", "-L",
                    f"{first},{last}", revision, "--", path)
    return {read_run(repo_root, sha)
            for sha in BLAME_SHA_LINE.findall(blame)}


def charge_hunk(repo_root, parent, hunk):
    return read_writers(repo_root, parent, hunk.old_path, hunk.old_start,
                        hunk.old_start + hunk.old_count - 1)


def charge_fix(repo_root, fix):
    """One charge per run or bucket that wrote lines the fix
    changed."""
    charged = set()
    for hunk in read_hunks(repo_root, fix):
        charged |= charge_hunk(repo_root, f"{fix}^", hunk)
    return Counter(charged)
