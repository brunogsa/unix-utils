import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path

from worktree_capacity import unique_fields


def git(repo, *args):
    result = subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True)
    return result.stdout.removesuffix("\n")


def output_receipts(entries, run):
    outputs = {}
    for entry in entries:
        receipt = json.loads(entry, object_pairs_hook=unique_fields)
        if not isinstance(receipt, dict) or receipt.keys() != {"run", "path", "sha256"}:
            raise ValueError("Each output requires a run, path and SHA-256")
        name = receipt["path"]
        digest = receipt["sha256"]
        if receipt["run"] != run or not isinstance(name, str):
            raise ValueError(f"Output must belong to {run}")
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"{name} requires a SHA-256 digest")
        if name in outputs or not safe_output(Path(name)):
            raise ValueError(f"{name} must identify a unique disposable output")
        outputs[name] = digest
    return outputs


def safe_output(path):
    if not path.parts or path.is_absolute():
        return False
    for part in path.parts:
        if part == ".." or part.lower().startswith((".env", ".git", "evidence", "proof")):
            return False
    return True


def tracked_files(path):
    entries = git(path, "ls-files", "-v", "--stage", "-z").split("\0")
    tracked = {}
    for entry in entries:
        if not entry:
            continue
        metadata, name = entry.split("\t", 1)
        flag, mode, oid, stage = metadata.split()
        if (flag, stage) != ("H", "0") or mode not in ("100644", "100755", "120000"):
            raise ValueError(f"{entry} requires a normal tracked index entry")
        tracked[name] = (mode, oid)
    return tracked


def checkout_files(directory):
    for entry in directory.iterdir():
        if entry.is_symlink() or entry.is_file():
            yield entry
        elif entry.is_dir() and any(entry.iterdir()):
            yield from checkout_files(entry)
        else:
            raise ValueError(f"{entry} has no verified contents")


def verify_output(file, digest):
    if not digest or file.is_symlink():
        raise ValueError(f"{file} requires a verified output receipt")
    with os.fdopen(os.open(file, os.O_RDONLY | os.O_NOFOLLOW), "rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != digest:
        raise ValueError(f"{file} must match its recorded output")


def tracked_blob(file, algorithm):
    if file.is_symlink():
        target = os.readlink(os.fsencode(file))
        digest = hashlib.new(algorithm, f"blob {len(target)}\0".encode())
        digest.update(target)
        return "120000", digest.hexdigest()
    with os.fdopen(os.open(file, os.O_RDONLY | os.O_NOFOLLOW), "rb") as source:
        info = os.fstat(source.fileno())
        mode = "100755" if info.st_mode & stat.S_IXUSR else "100644"
        digest = hashlib.new(algorithm, f"blob {info.st_size}\0".encode())
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
        return mode, digest.hexdigest()


def verify_tracked_file(file, *, expected, algorithm):
    if tracked_blob(file, algorithm) != expected:
        raise ValueError(f"{file} must match its indexed contents and mode")


def verify_update(path, *, target, rebase=False):
    tracked = tracked_files(path)
    algorithm = git(path, "rev-parse", "--show-object-format")
    for name, expected in tracked.items():
        file = path / name
        if any((path / parent).is_symlink() for parent in reversed(Path(name).parents)):
            raise ValueError(f"{file} must have real parent directories")
        verify_tracked_file(file, expected=expected, algorithm=algorithm)
    incoming = git(path, "ls-tree", "-rz", "--name-only", target)
    names = set(incoming.split("\0"))
    if rebase:
        replay = git(path, "log", "--format=", "--name-only", "--no-renames", "-z", f"{target}..HEAD")
        names.update(replay.split("\0"))
    for name in names - tracked.keys() - {""}:
        verify_available_path(path, name=Path(name), tracked=tracked)


def verify_available_path(path, *, name, tracked):
    for parent in reversed(name.parents):
        directory = path / parent
        if str(parent) in tracked:
            return
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError(f"{directory} blocks checkout of {name}")
    if os.path.lexists(path / name):
        raise ValueError(f"{path / name} must stay vacant before checkout")


def verify_contents(path, outputs, dependencies):
    tracked = tracked_files(path)
    if tracked.keys() & set(dependencies):
        raise ValueError(f"{path} must leave dependency links untracked")
    changes = git(path, "--no-optional-locks", "status", "--porcelain", "-z", "--untracked-files=no")
    if changes:
        raise ValueError(f"{path} contains staged or unstaged changes")
    algorithm = git(path, "rev-parse", "--show-object-format")
    for file in checkout_files(path):
        name = str(file.relative_to(path))
        if name == ".git" or (name in dependencies and file.is_symlink()):
            continue
        if name in tracked:
            verify_tracked_file(file, expected=tracked.pop(name), algorithm=algorithm)
        else:
            verify_output(file, outputs.get(name))
    if tracked:
        raise ValueError(f"{path} must contain {next(iter(tracked))}")
