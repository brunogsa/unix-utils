import atexit
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory


@cache
def cached_executable(script):
    directory = TemporaryDirectory(prefix="shell-stub-")
    atexit.register(directory.cleanup)
    launcher = Path(directory.name) / "run"
    launcher.write_text(script, encoding="utf-8")
    launcher.chmod(0o755)
    return launcher


def link_executable(path, script):
    executable = cached_executable(script)
    if not path.is_symlink():
        path.symlink_to(executable)
    elif path.readlink() != executable:
        raise ValueError(f"Unexpected launcher for {path}")


def write_shell_stub(path, script):
    shebang, _, body = script.partition("\n")
    if shebang not in ("#!/bin/bash", "#!/bin/sh", "#!/usr/bin/env bash"):
        raise ValueError(f"Expected a shell stub, got {shebang!r}")
    link_executable(path, f'{shebang}\n. "$0.fixture"\n')
    path.with_name(path.name + ".fixture").write_text(body, encoding="utf-8")
