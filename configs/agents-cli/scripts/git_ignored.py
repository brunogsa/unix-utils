"""Drop the paths git ignores.

No repo tool may collect or count a file inside a gitignored
folder under skills/. `git check-ignore` is the one source of
what is ignored, so no tool keeps its own list of names.

A path outside a git work tree, or a git failure, keeps the
path: a tool run outside a repo reads everything, as before.
"""

import os
import subprocess
from pathlib import Path

CHECK_IGNORE_FOUND_SOME = 0
CHECK_IGNORE_FOUND_NONE = 1


def physical_path(path):
    """The absolute path with its folders resolved through
    symlinks, spelled the way git spells the work tree."""
    absolute = Path(os.path.abspath(path))
    return absolute.parent.resolve() / absolute.name


def find_worktree_root(directory):
    """The top folder of the git work tree holding
    `directory`, or None outside one."""
    folder = Path(directory).resolve()
    while not folder.is_dir():
        folder = folder.parent
    result = subprocess.run(
        ["git", "-C", str(folder), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return Path(result.stdout.strip()).resolve()


def drop_ignored(paths, worktree=None):
    """The paths, in order, without those git ignores.

    `worktree` is the work tree top shared by every path; it
    is looked up from the first path when omitted.
    """
    kept = list(paths)
    if not kept:
        return kept
    physical = {path: physical_path(path) for path in kept}
    top = worktree or find_worktree_root(physical[kept[0]].parent)
    if top is None:
        return kept
    managed = top / ".worktrees"
    kept = [path for path in kept if not physical[path].is_relative_to(managed)]
    inside = [path for path in kept if physical[path].is_relative_to(top)]
    if not inside:
        return kept
    result = subprocess.run(
        ["git", "-C", str(top), "check-ignore", "--stdin", "-z"],
        input="\0".join(str(physical[path]) for path in inside),
        capture_output=True,
        text=True,
    )
    if result.returncode not in (CHECK_IGNORE_FOUND_SOME, CHECK_IGNORE_FOUND_NONE):
        return kept
    ignored = set(result.stdout.split("\0"))
    return [path for path in kept if str(physical[path]) not in ignored]
