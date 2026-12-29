import os
import re
import stat
from pathlib import Path


def _in_checkout(*, root, target):
    return ".worktrees" not in target.relative_to(root).parts


def is_checkout_path(*, repo, source):
    try:
        return _in_checkout(root=Path(repo).resolve(strict=True), target=source.resolve(strict=True))
    except (OSError, RuntimeError, ValueError):
        return False


def is_safe_source(repo, source, *, interpreter_bin=None):
    try:
        root = repo.resolve(strict=True)
        pending = [source.resolve(strict=True)]
        if interpreter_bin is not None:
            interpreter_bin = interpreter_bin.resolve()
        visited = set()
        while pending:
            target = pending.pop()
            if not _in_checkout(root=root, target=target):
                return False
            if target in visited or not stat.S_ISDIR(target.stat().st_mode):
                continue
            visited.add(target)
            pending.extend(_directory_and_link_targets(target, root=root, interpreter_bin=interpreter_bin))
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def _directory_and_link_targets(directory, *, root, interpreter_bin):
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                yield Path(entry.path)
            elif entry.is_symlink() and not _uses_external_python(
                root=root, link=Path(entry.path), interpreter_bin=interpreter_bin
            ):
                yield Path(entry.path).resolve(strict=True)


def _uses_external_python(*, root, link, interpreter_bin):
    if link.parent != interpreter_bin or not re.fullmatch(r"python(?:\d+(?:\.\d+)?)?", link.name):
        return False
    primary = root.parent.parent if root.parent.name == ".worktrees" else root
    visited = set()
    while link.is_symlink():
        if link in visited:
            return False
        visited.add(link)
        target = link.parent / link.readlink()
        link = target.parent.resolve(strict=True) / target.name
        if link.is_relative_to(primary) and not _in_checkout(root=root, target=link):
            raise ValueError(link)
    return not link.is_relative_to(primary) and link.is_file() and os.access(link, os.X_OK)
