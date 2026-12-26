import hashlib
import json
import os
import re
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
        flag, mode, _, stage = metadata.split()
        if (flag, stage) != ("H", "0") or mode not in ("100644", "100755", "120000"):
            raise ValueError(f"{entry} requires a normal tracked index entry")
        tracked[name] = mode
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


def verify_contents(path, outputs, dependencies):
    tracked = tracked_files(path)
    if tracked.keys() & set(dependencies):
        raise ValueError(f"{path} must leave dependency links untracked")
    changes = git(path, "--no-optional-locks", "status", "--porcelain", "-z", "--untracked-files=no")
    if changes:
        raise ValueError(f"{path} contains staged or unstaged changes")
    for file in checkout_files(path):
        name = str(file.relative_to(path))
        if name == ".git" or (name in dependencies and file.is_symlink()):
            continue
        if file.is_symlink() and tracked.get(name) != "120000":
            raise ValueError(f"{file} must be a regular file")
        if name not in tracked:
            verify_output(file, outputs.get(name))
