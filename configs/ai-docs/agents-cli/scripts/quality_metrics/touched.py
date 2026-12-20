"""Finds the code a change touched, as line numbers per file.

A whitespace-only edit and a detected rename carry no touched
lines, so the code they move is never bound by a limit.
"""

import re
import subprocess
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional, Set

# A file with no recorded hunks (a new file, or one named by
# --files) is touched on every line.
WHOLE_FILE = None

HUNK_HEADER = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@")
NEW_FILE_HEADER = "+++ b/"
DELETED_FILE_HEADER = "+++ /dev/null"
GIT_SYMLINK_MODE = "120000"
FULL_COMMIT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
PinnedReader = tuple[Path, frozenset[str], Callable[[str, str], str]]
_PINNED_FILE_TEXTS: ContextVar[Optional[PinnedReader]] = ContextVar("pinned_file_texts", default=None)

# The git diff every lookup here starts from;
# core.quotepath=false keeps non-ASCII paths unquoted.
DIFF_COMMAND = (
    "-c", "core.quotepath=false", "diff", "--relative", "--no-ext-diff",
)

# NUL-separated (-z) output skips git's path quoting.
UNTRACKED_LISTING = ("ls-files", "-z", "--others", "--exclude-standard")

DIFF_ARGUMENTS = (
    *DIFF_COMMAND, "--no-color",
    "--src-prefix=a/", "--dst-prefix=b/",
    "-M", "-w", "--ignore-blank-lines", "-U0",
)


class GitError(RuntimeError):
    """A git command the touched-line lookup depends on
    failed."""


@dataclass(frozen=True)
class Target:
    """One file to measure, with the lines the change touched.

    `path` can be a temporary copy; `repo_path` names the
    real file, relative to the repo, and is None when `path`
    is already it.
    """

    path: Path
    language: Optional[str]
    touched_lines: Optional[Set[int]]
    repo_path: Optional[str] = None

    # The lizard nesting column the language declares.
    nesting_reader: str = "nd"

    # Times each global function tool; None runs it bare.
    tool_policy: Optional[object] = field(default=None, compare=False)

    def touches(self, first_line, last_line):
        if self.touched_lines is None:
            return True
        return any(first_line <= line <= last_line for line in self.touched_lines)


def repo_root():
    """The repo's top-level directory, whatever the working
    directory."""
    return Path(_git("rev-parse", "--show-toplevel").strip())


def repo_root_and_pinned_refs(revisions):
    if not all(ref == "HEAD" or FULL_COMMIT_ID.fullmatch(ref) for ref in revisions):
        return None
    base_ref, head_ref = revisions
    try:
        output = _git("rev-parse", "--show-toplevel", "--revs-only", "--end-of-options",
                      f"{base_ref}^{{commit}}", f"{head_ref}^{{commit}}", "--")
        root, base, head = output.splitlines()
    except (GitError, ValueError):
        return None
    if Path(root) != Path.cwd() or root != root.strip():
        return None
    if not all(FULL_COMMIT_ID.fullmatch(ref) for ref in (base, head)):
        return None
    return Path(root), {"base": base, "head": head}


def touched_files_since(base_ref):
    """Map each changed or new file to its touched lines.

    The diff covers the working tree against `base_ref`,
    so staged and unstaged edits both count.
    New files git does not track yet are touched on every line.
    Paths are relative to the repo root whatever the working
    directory, so a run from a subdirectory still sees every
    change.
    """
    root = _git("rev-parse", "--show-toplevel").strip()
    touched = _touched_lines_in_diff(_git(*DIFF_ARGUMENTS, base_ref, cwd=root))

    # NUL-separated output skips git's path quoting, which would
    # otherwise turn a name like café.go into "caf\303\251.go".
    untracked = _git(*UNTRACKED_LISTING, cwd=root).split("\0")
    for path in filter(None, untracked):
        touched[path] = WHOLE_FILE
    return touched


def touched_files_between(base_ref, head_ref):
    """Map each file the range `base_ref...head_ref` changed to
    its touched lines."""
    return _touched_lines_in_diff(_git(*DIFF_ARGUMENTS, f"{base_ref}...{head_ref}"))


@dataclass(frozen=True)
class Change:
    """A file the range changed: its path at the base (None
    when added), and at the head (None when deleted)."""

    old_path: Optional[str]
    new_path: Optional[str]


def changes_in_range(base_ref, head_ref):
    return _name_status_changes(f"{base_ref}...{head_ref}")


def all_changes_between(base_ref, head_ref):
    """List every file `head_ref` changed against `base_ref`,
    an added one with no base-side path and a deleted one with
    no head-side path; git pairs renames."""
    return _name_status_changes(base_ref, head_ref)


def _name_status_changes(*revisions):
    output = _git(*DIFF_COMMAND, "--name-status", "-M", *revisions)
    changes = []
    for line in output.splitlines():
        status, *paths = line.split("\t")
        if status.startswith("A"):
            changes.append(Change(None, paths[0]))
        elif status.startswith("D"):
            changes.append(Change(paths[0], None))
        else:
            changes.append(Change(paths[0], paths[-1]))
    return changes


def ref_exists(ref):
    """True when `ref` names a commit in this repo."""
    try:
        _git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    except GitError:
        return False
    return True


def merge_base(base_ref, head_ref):
    """The commit a three-dot range `base_ref...head_ref`
    diffs from."""
    return _git("merge-base", base_ref, head_ref).strip()


def file_text_at(ref, path):
    """The text of `path` (relative to the working directory)
    as of `ref`."""
    cache = _PINNED_FILE_TEXTS.get()
    if cache is not None:
        directory, refs, read_text = cache
        if ref in refs and Path.cwd() == directory:
            return read_text(ref, path)
    return _read_file_text_at(ref, path)


@contextmanager
def reuse_pinned_file_texts(refs):
    read_text = lru_cache(_read_file_text_at)
    pinned_refs = frozenset(ref for ref in refs if FULL_COMMIT_ID.fullmatch(ref))
    token = _PINNED_FILE_TEXTS.set((Path.cwd(), pinned_refs, read_text))
    try:
        yield
    finally:
        _PINNED_FILE_TEXTS.reset(token)


def _read_file_text_at(ref, path):
    result = _git(
        "cat-file", "--batch=%(objecttype)", "--follow-symlinks", "-z",
        input_text=f"{ref}:./{path}\0",
    )
    object_type, _, source = result.partition("\n")
    if object_type != "blob":
        raise GitError(f"{ref}:{path} does not resolve to a file in the committed tree")
    return source.removesuffix("\n")


def symbolic_links_at(ref):
    entries = _git("ls-tree", "-r", "-z", "--full-tree", ref).split("\0")
    return frozenset(
        entry.partition("\t")[2] for entry in entries
        if entry.startswith(f"{GIT_SYMLINK_MODE} ")
    )


def commit_count_since(path, since):
    """How many commits touched `path` (relative to the working
    directory) since `since`, a git date such as `90.days`.

    Every commit counts, a sweep across many files included.
    """
    return len(_git("log", f"--since={since}", "--format=%H", "--", path).split())


def _touched_lines_in_diff(diff_text):
    touched = {}
    current_path = None
    for line in diff_text.splitlines():
        if line.startswith(DELETED_FILE_HEADER):
            current_path = None
        elif line.startswith(NEW_FILE_HEADER):
            # A name holding a space gets a trailing tab.
            current_path = line[len(NEW_FILE_HEADER):].rstrip("\t")
            touched.setdefault(current_path, set())
        elif current_path and (hunk := HUNK_HEADER.match(line)):
            touched[current_path].update(_hunk_lines(hunk))
    return touched


def _hunk_lines(hunk):
    first_line = int(hunk.group(1))
    added_count = 1 if hunk.group(2) is None else int(hunk.group(2))
    if added_count == 0:
        # A deletion-only hunk adds no line, so it marks the
        # lines on both sides of the gap: a function holding
        # either one changed.
        return {first_line, first_line + 1}
    return set(range(first_line, first_line + added_count))


def _git(*arguments, cwd=None, input_text=None):
    # A binary or Latin-1 file must not crash the run, so bytes
    # that are not UTF-8 decode to a replacement character.
    result = subprocess.run(
        ["git", *arguments], input=input_text, capture_output=True, text=True,
        encoding="utf-8", errors="replace", cwd=cwd,
    )
    if result.returncode != 0:
        raise GitError(f"git {' '.join(arguments)} failed: {result.stderr.strip()}")
    return result.stdout
