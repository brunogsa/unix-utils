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
import importlib
import json
import re
import subprocess
from collections import Counter, namedtuple

review_runs = importlib.import_module("review_runs")

RUN_TRAILER_KEY = "Claude-Run"
NO_SKILL_RUN = "no skill run"
UNATTRIBUTED = "unattributed"

RunKey = namedtuple("RunKey", "skill run_id")
FixedHunk = namedtuple("FixedHunk", "old_path old_start old_count")

BLAME_SHA_LINE = re.compile(r"^([0-9a-f]{40}) \d+ (\d+)", re.M)
HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+")
FUNCTION_START = re.compile(
    r"^\s*(?:(?:export|async|public|private|static)\s+)*"
    r"(?:def|function|func|fn)\b")
BLOCK_CLOSER = re.compile(r"[})\]]")

# A closer line ending this way closes a wrapped signature, such
# as `) -> int:` or `) {`, so the body follows it.
SIGNATURE_END = (":", "{")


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


def read_writers(*, repo_root, revision, path, first, last):
    """The runs that last changed lines `first` to `last`, with
    moves between files and re-indents ignored. The whole file
    is blamed: `-L` switches off cross-file move detection."""
    blame = run_git(repo_root, "blame", "-w", "-M", "-C", "--porcelain",
                    revision, "--", path)
    writer_shas = {sha for sha, line in BLAME_SHA_LINE.findall(blame)
                   if first <= int(line) <= last}
    return {read_run(repo_root, sha) for sha in writer_shas}


def indent_of(line):
    return len(line) - len(line.lstrip())


def end_of_function(lines, start):
    """The last line of the function starting at `start`: its
    body, plus a closing bracket line at its own indent."""
    base_indent = indent_of(lines[start - 1])
    end = start
    for number in range(start + 1, len(lines) + 1):
        line = lines[number - 1]
        if not line.strip():
            continue
        if indent_of(line) > base_indent:
            end = number
            continue
        if BLOCK_CLOSER.match(line.lstrip()):
            end = number
            if line.rstrip().endswith(SIGNATURE_END):
                continue
        break
    return end


def find_enclosing_function(lines, after):
    """The (first, last) lines of the nearest function holding
    the gap between line `after` and the next, or None."""
    for start in range(after, 0, -1):
        if FUNCTION_START.match(lines[start - 1]):
            end = end_of_function(lines, start)
            if end > after:
                return start, end
    return None


def charge_added_lines(repo_root, parent, hunk):
    """A fix that only adds lines charges the runs that wrote
    the enclosing function, else the run that wrote the line
    above."""
    old_file = run_git(repo_root, "show", f"{parent}:{hunk.old_path}")
    function = find_enclosing_function(old_file.splitlines(),
                                       hunk.old_start)
    first, last = function or (max(hunk.old_start, 1),) * 2
    return read_writers(repo_root=repo_root, revision=parent,
                        path=hunk.old_path, first=first, last=last)


def charge_hunk(repo_root, parent, hunk):
    if hunk.old_path is None:
        return {UNATTRIBUTED}
    if hunk.old_count == 0:
        return charge_added_lines(repo_root, parent, hunk)
    return read_writers(repo_root=repo_root, revision=parent,
                        path=hunk.old_path, first=hunk.old_start,
                        last=hunk.old_start + hunk.old_count - 1)


def charge_fix(repo_root, fix):
    """One charge per run or bucket that wrote lines the fix
    changed. A hunk whose blame git cannot read, such as a
    commit a force-push dropped, charges UNATTRIBUTED."""
    charged = set()
    for hunk in read_hunks(repo_root, fix):
        try:
            charged |= charge_hunk(repo_root, f"{fix}^", hunk)
        except subprocess.CalledProcessError:
            charged.add(UNATTRIBUTED)
    return Counter(charged)


def charge_fixes(repo_root, fixes):
    """The charges of every fix, summed."""
    total = Counter()
    for fix in fixes:
        total += charge_fix(repo_root, fix)
    return total


def write_defect_rows(counts_path, rows):
    """Merge `rows` ({run id: {count key: value}}) into the
    committed counts file.

    The store's own check refuses a key outside its allowlist
    and a value that is no number, UTC time or opaque id, so no
    commit, path or line gets in. A refused row raises
    StoreError before the file is touched."""
    store = review_runs.learning_store()
    counts = store.read_counts(counts_path)
    for run_id, row in rows.items():
        counts.setdefault(run_id, {}).update(row)
    store.check_counts(counts_path, counts)
    store.replace_whole_file(
        counts_path, json.dumps(counts, sort_keys=True) + "\n")


def defect_rows(charges, unreachable_runs):
    """One counts row per charged run. A run whose commit could
    not be reached gets only the unavailable key, never a count
    of 0 or a partial count."""
    store = review_runs.learning_store()
    rows = {run.run_id: {store.INJECTED_DEFECTS_KEY: count}
            for run, count in charges.items() if isinstance(run, RunKey)}
    for run in unreachable_runs:
        rows[run.run_id] = {store.INJECTED_DEFECTS_UNAVAILABLE_KEY: 1}
    return rows


def record_defects(counts_path, charges, unreachable_runs=()):
    """Write each charged run's injected-defect count to the
    counts file."""
    write_defect_rows(counts_path, defect_rows(charges, unreachable_runs))
