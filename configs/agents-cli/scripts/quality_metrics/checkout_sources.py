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
    if not link.is_file() or not os.access(link, os.X_OK):
        return False
    current = link.parent
    pending = [link.name]
    while pending:
        part = pending.pop()
        current = current.parent if part == ".." else current / part
        is_checkout_entry = current.is_relative_to(primary) and current not in root.parents
        if is_checkout_entry and not _in_checkout(root=root, target=current):
            raise ValueError(current)
        if not current.is_symlink():
            continue
        pending.extend(reversed(current.readlink().parts))
        current = current.parent
    return not current.is_relative_to(primary)
