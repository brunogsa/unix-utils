import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import fast_check_hook
from quality_metrics.atomic_write import write_text_atomically

SCRIPTS = Path(__file__).resolve().parent
DOCS = SCRIPTS.parent / "tools/doc-format"
RUNNER = "run-fast-checks.py"
REGULAR_MODES = {b"100644", b"100755"}
STAGED_BYTES = 16 * 1024 * 1024


def git(*args, data=b"", deadline, env=None):
    command = ["git", "--no-replace-objects", *args]
    if fast_check_hook.failure_fd is not None:
        return fast_check_hook.staged_command(command, deadline=deadline, input=data, env=env, check=True).stdout
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env=env, start_new_session=True,
    ) as process:
        try:
            output, errors = process.communicate(data, timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.communicate()
            raise
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, command, output, errors)
        return output


def git_path(option, deadline):
    output = git("rev-parse", "--path-format=absolute", option, deadline=deadline)
    return Path(os.fsdecode(output.rstrip(b"\n")))


def resolve(revision, deadline):
    return git(
        "rev-parse", "--verify", "--end-of-options", revision, deadline=deadline,
    ).decode().strip()


def staged_pair(deadline):
    index = git("rev-parse", "--path-format=absolute", "--git-path", "index", deadline=deadline)
    source = Path(os.fsdecode(index.rstrip(b"\n")))
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / "index"
        if source.exists():
            if source.stat().st_size > STAGED_BYTES:
                raise TimeoutError
            copy.write_bytes(source.read_bytes())
        environment = dict(os.environ, GIT_INDEX_FILE=str(copy))
        tree = git("write-tree", deadline=deadline, env=environment).decode().strip()
    if git("rev-parse", "--revs-only", "HEAD", deadline=deadline).strip():
        return resolve("HEAD^{commit}", deadline), tree
    empty = git("hash-object", "-t", "tree", "--stdin", deadline=deadline)
    return empty.decode().strip(), tree


def review_pair(base, head, deadline):
    before = resolve(base + "^{commit}", deadline)
    after = resolve(head + "^{commit}", deadline)
    return before, resolve(after + "^{tree}", deadline)


@dataclass(frozen=True)
class Change:
    path: Path
    old: Path | None
    new: Path


def changed_files(base, tree, directory, deadline, staged):
    raw = git(
        "diff-tree", "-r", "-z", "--raw", "--no-abbrev", "--no-renames",
        "--no-ext-diff", base, tree, "--", deadline=deadline,
    )
    records = iter(raw.split(b"\0")[:-1])
    changes = []
    blobs = {}
    for header, name in zip(records, records):
        if time.monotonic() >= deadline:
            raise TimeoutError
        old_mode, mode, before, after, _ = header[1:].split()
        if mode not in REGULAR_MODES or before == after:
            continue
        path = Path(os.fsdecode(name))
        if path.suffix.lower() not in {".py", ".pyi", ".md", ".sh", ".bash"}:
            continue
        new = blobs.setdefault(after, directory / (after.decode() + path.suffix))
        old = None
        if old_mode in REGULAR_MODES:
            old = blobs.setdefault(before, directory / (before.decode() + path.suffix))
        changes.append(Change(path, old, new))
    if blobs:
        read_blobs(blobs, deadline, staged)
    return changes


def read_blobs(blobs, deadline, staged):
    data = b"".join(oid + b"\n" for oid in blobs)
    if staged:
        sizes = git("cat-file", "--batch-check=%(objectsize)", data=data, deadline=deadline)
        if sum(map(int, sizes.splitlines())) > STAGED_BYTES:
            raise TimeoutError
    batch = git("cat-file", "--batch", data=data, deadline=deadline)
    offset = 0
    for oid, target in blobs.items():
        if time.monotonic() >= deadline:
            raise TimeoutError
        end = batch.index(b"\n", offset)
        actual, kind, length = batch[offset:end].split()
        if actual != oid or kind != b"blob":
            raise ValueError(f"Expected blob {oid!r}")
        offset = end + 1
        target.write_bytes(batch[offset:offset + int(length)])
        offset += int(length) + 1


def frozen_sources():
    yield SCRIPTS / RUNNER
    yield Path(__file__)
    yield SCRIPTS / "fast_check_hook.py"
    yield SCRIPTS / "python_diagnostics.py"
    for module in (
        "__init__", "atomic_write", "deadline", "declaration", "describe_callbacks",
        "functions", "repo_paths", "size", "tools", "touched",
    ):
        yield SCRIPTS / "quality_metrics" / f"{module}.py"
    for checker in (
        "check-density", "check-bullet-structure", "check-bullet-gap", "get-changed-lines",
        "input_readability", "sibling_module_loader",
    ):
        yield DOCS / f"{checker}.py"


def install_directory():
    for key in tuple(os.environ):
        if key.startswith("GIT_") and key not in {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM"}:
            del os.environ[key]
    deadline = time.monotonic() + 10
    if git_path("--show-toplevel", deadline) != Path.cwd():
        raise ValueError("Run --install from the repository root")
    common = git_path("--git-common-dir", deadline)
    hooks = common / "hooks"
    configured = git("rev-parse", "--path-format=absolute", "--git-path", "hooks", deadline=deadline)
    location = Path(os.fsdecode(configured.rstrip(b"\n")))
    if location != hooks or location.is_symlink() or hooks.is_symlink():
        raise ValueError(f"Expected hooks in {hooks}, found {location}")
    return common


def install():
    common = install_directory()
    hooks = common / "hooks"
    hook = hooks / "pre-commit"
    bundle = common / "fast-checks"
    script = bundle / "scripts" / RUNNER
    command = shlex.join([sys.executable, "-I", str(script), "--staged"])
    launcher = f"#!/bin/sh\nexec {command}\n"
    if hook.is_symlink() or (hook.exists() and hook.read_bytes() != launcher.encode()):
        raise ValueError(f"Refusing to replace {hook}")
    for source in frozen_sources():
        relative = source.relative_to(SCRIPTS.parent)
        destination = bundle / relative
        if source.is_symlink() or destination.resolve() != destination:
            raise ValueError(f"Refusing symlink in {relative}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomically(destination, source.read_text(encoding="utf-8"), ".install-")
    hooks.mkdir(exist_ok=True)
    if hook.exists():
        hook.chmod(0o755)
        return
    with tempfile.NamedTemporaryFile(dir=hooks) as temporary:
        temporary.write(launcher.encode())
        temporary.flush()
        os.chmod(temporary.name, 0o755)
        os.link(temporary.name, hook)
