import atexit
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory


@cache
def shell_launcher(shebang):
    directory = TemporaryDirectory(prefix="shell-stub-")
    atexit.register(directory.cleanup)
    launcher = Path(directory.name) / "run"
    launcher.write_text(f'{shebang}\n. "$0.fixture"\n', encoding="utf-8")
    launcher.chmod(0o755)
    return launcher


def write_shell_stub(path, script):
    shebang, _, body = script.partition("\n")
    if shebang not in ("#!/bin/bash", "#!/bin/sh", "#!/usr/bin/env bash"):
        raise ValueError(f"Expected a shell stub, got {shebang!r}")
    launcher = shell_launcher(shebang)
    if not path.is_symlink():
        path.symlink_to(launcher)
    elif path.readlink() != launcher:
        raise ValueError(f"Unexpected launcher for {path}")
    path.with_name(path.name + ".fixture").write_text(body, encoding="utf-8")
