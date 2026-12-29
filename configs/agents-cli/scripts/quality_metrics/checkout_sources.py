import os
import re
import stat
from pathlib import Path

MAX_SYMLINK_HOPS = 40


def _in_checkout(*, root, target):
    parts = target.relative_to(root).parts
    if ".worktrees" in parts:
        return False
    managed = root / ".worktrees"
    return not parts or not managed.is_dir() or not managed.samefile(root / parts[0])


def is_checkout_path(*, repo, source):
    try:
        return _in_checkout(root=Path(repo).resolve(strict=True), target=source.resolve(strict=True))
    except (OSError, RuntimeError, ValueError):
        return False


def is_safe_source(repo, source, *, interpreter_bin=None):
    try:
        root = repo.resolve(strict=True)
        links = _EnvironmentLinks(root=root, interpreter_bin=interpreter_bin) if interpreter_bin else None
        pending = [links.follow(source.absolute()) if links else source.resolve(strict=True)]
        visited = set()
        while pending:
            target = pending.pop()
            if not _in_checkout(root=root, target=target):
                return False
            details = target.stat()
            identity = (details.st_dev, details.st_ino)
            if identity in visited or not stat.S_ISDIR(details.st_mode):
                continue
            visited.add(identity)
            pending.extend(_directory_and_link_targets(target, links=links))
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def _directory_and_link_targets(directory, *, links):
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                yield Path(entry.path)
                continue
            if not entry.is_symlink():
                continue
            link = Path(entry.path)
            target = links.follow(link, start=directory) if links else link.resolve(strict=True)
            if not links or not links.is_system_python(link=link, target=target):
                yield target


class _EnvironmentLinks:
    def __init__(self, *, root, interpreter_bin):
        self.root = root
        managed = root.parent.parent / ".worktrees"
        is_linked = managed.is_dir() and root.parent.samefile(managed)
        self.primary = root.parent.parent if is_linked else root
        worktrees = root.parent if is_linked else root / ".worktrees"
        self.boundaries = {}
        for directory in (self.primary, worktrees, root):
            if directory.is_dir():
                details = directory.stat()
                self.boundaries[details.st_dev, details.st_ino] = directory
        self.interpreter_bin = interpreter_bin

    def follow(self, path, *, start=Path("/")):
        pending = list(reversed(path.relative_to(start).parts))
        current = start
        hops = 0
        while pending:
            part = pending.pop()
            current = current.parent if part == ".." else current / part
            details = current.lstat()
            current = self.boundaries.get((details.st_dev, details.st_ino), current)
            self._check_component(current)
            if stat.S_ISLNK(details.st_mode):
                hops += 1
                if hops > MAX_SYMLINK_HOPS:
                    raise ValueError(current)
                pending.extend(reversed(current.readlink().parts))
                current = current.parent
        return current

    def _check_component(self, current):
        if current.is_relative_to(self.primary) and current not in self.root.parents:
            if not _in_checkout(root=self.root, target=current):
                raise ValueError(current)

    def is_system_python(self, *, link, target):
        if target.is_relative_to(self.primary):
            return False
        if not re.fullmatch(r"python(?:\d+(?:\.\d+)?)?", link.name):
            return False
        return link.parent.samefile(self.interpreter_bin) and target.is_file() and os.access(target, os.X_OK)
