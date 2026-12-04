"""Checks the commit-evidence hook runs on a path a git add step
stages, before it trusts that path's mtime.
"""

from pathlib import Path


def is_file_inside(path: Path, directory: Path) -> bool:
    # A symlink makes the mtime check date its target, which can
    # sit outside the repo the commit reads.
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError):
        return False
    return resolved.is_file() and resolved.is_relative_to(directory.resolve())
