"""The evidence-stamp line capture-tdd-evidence.py prints
after it appends an entry to a tdd-green-coder evidence file.

The line carries the sha256 of the entry it wrote, so whoever
reads the run's output can tell that entry from one typed by
hand. The script and the commit-evidence hook both compute the
digest here, so the two can never disagree on it.
"""

import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import time
from pathlib import Path

# The entry line holding the sha256 of the full raw log a run
# saved, so a log edited after the run no longer matches it.
LOG_DIGEST_LINE = re.compile(r"^log-sha256: ([0-9a-f]{64})$")


def format_log_digest_line(log: bytes) -> str:
    return f"log-sha256: {hashlib.sha256(log).hexdigest()}"


def get_entry_digest(entry: str) -> str:
    # Surrounding whitespace is dropped, since a reader slicing
    # the file from one header to the next keeps the newlines
    # around the entry.
    return hashlib.sha256(entry.strip().encode("utf-8")).hexdigest()


def format_stamp_line(kind: str, digest: str) -> str:
    return f"evidence-stamp: {kind} {digest}"


TEMPORARY_PREFIX = "temporary: "
APPROVAL_LINE = re.compile(r"temporary:([A-Za-z0-9._-]+):([0-9a-f]{64})\t([A-Za-z0-9_-]+)\t([1-9][0-9]{0,18})")


def get_repository(directory: Path) -> dict[str, str]:
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel", "HEAD"], cwd=directory, check=True, capture_output=True, text=True
    )
    root, head = result.stdout.splitlines()
    return {"root": str(Path(root).resolve()), "cwd": str(directory.resolve()), "head": head}


def check_scratch_file(path: Path, root: Path) -> None:
    if not path.is_absolute() or len(str(path).splitlines()) != 1:
        raise ValueError(f"{path!r} must be an absolute, single-line path")
    if path.parent.resolve().is_relative_to(root):
        raise ValueError(f"{path} must be outside the worktree")
    if path.is_symlink() or ".." in path.parts:
        raise ValueError(f"{path} must have a direct path to a regular file")
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError(f"{path} must be a regular file with a single link")


def get_input_digest(path: Path, root: Path) -> str:
    check_scratch_file(path, root)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as source:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError(f"{path} must be a regular file")
        digest = hashlib.sha256()
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest()


def check_declared_inputs(command: str, inputs: list[str], directory: Path) -> None:
    for word in shlex.split(command):
        path = Path(directory, word.split("=", 1)[-1].split("::", 1)[0])
        if len(str(path)) > 1024:
            continue
        if path.is_file() and path.resolve() not in {Path(name).resolve() for name in inputs}:
            raise ValueError(f"declare --input {path} for the temporary check")


def get_temporary_check(arguments, directory: Path) -> dict:
    required = [arguments.reason, arguments.expect, arguments.command]
    if any(not value or not value.strip() for value in required):
        raise ValueError("temporary checks need a nonblank --reason, --expect and command")
    if any(len(value.splitlines()) != 1 or not value.isprintable() for value in required):
        raise ValueError("temporary check arguments must be printable single lines")
    repo = get_repository(directory)
    root = Path(repo["root"])
    if any(not path.isprintable() for path in arguments.input):
        raise ValueError("each --input must fit on one line")
    if arguments.kind == "NEVER-RED":
        raise ValueError("temporary checks need a real failure")
    check_scratch_file(arguments.log, root)
    check_declared_inputs(arguments.command, arguments.input, directory)
    return {
        **repo, "label": arguments.label, "command": arguments.command,
        "reason": arguments.reason, "expect": arguments.expect,
        "inputs": {name: get_input_digest(Path(name), root) for name in arguments.input},
    }


def format_temporary_line(arguments) -> str:
    capture = {"check": arguments.check, "log": str(arguments.log), "started": time.time_ns()}
    return TEMPORARY_PREFIX + json.dumps(capture, sort_keys=True)


def get_temporary_pin(entry: str, label: str) -> str:
    return f"temporary:{label}:{get_entry_digest(entry)}"


def confirm_temporary_approval(evidence: Path, label: str) -> None:
    text = evidence.read_text(encoding="utf-8")
    red = text[text.rindex("=== RED "):]
    prefix = get_temporary_pin(red, label) + "\t"
    directory = Path(os.environ.get("AGENT_CLI_TDD_RED_PIN_DIR", "/tmp/agent-cli/tdd-red-pins"))
    store = directory / "red-pins.txt"
    for path in (directory, store):
        status = path.lstat()
        if path.is_symlink() or status.st_uid != os.getuid() or status.st_mode & 0o077:
            raise ValueError(f"verifier approval for {label} needs an owner-only store")
    if store.is_file() and any(
        line.startswith(prefix) and APPROVAL_LINE.fullmatch(line) for line in store.read_text().splitlines()
    ):
        return
    raise ValueError(f"the verifier hook must approve the current temporary RED for {label}")
