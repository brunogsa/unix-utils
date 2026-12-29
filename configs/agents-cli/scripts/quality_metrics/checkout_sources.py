import os
import stat
from pathlib import Path


def _in_checkout(*, root, target):
    return ".worktrees" not in target.relative_to(root).parts


def is_checkout_path(*, repo, source):
    try:
        return _in_checkout(root=Path(repo).resolve(strict=True), target=source.resolve(strict=True))
    except (OSError, RuntimeError, ValueError):
        return False


def is_safe_source(repo, source):
    try:
        root = repo.resolve(strict=True)
        pending = [source.resolve(strict=True)]
        visited = set()
        while pending:
            target = pending.pop()
            if not _in_checkout(root=root, target=target):
                return False
            if target in visited or not stat.S_ISDIR(target.stat().st_mode):
                continue
            visited.add(target)
            pending.extend(_directory_and_link_targets(target))
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def _directory_and_link_targets(directory):
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.is_symlink():
                yield Path(entry.path).resolve(strict=True)
            elif entry.is_dir(follow_symlinks=False):
                yield Path(entry.path)
