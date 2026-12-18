import os
import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def use_ascii_default_for_document(monkeypatch):
    def apply(document):
        original_open = Path.open

        def open_with_ascii_default(path, mode="r", buffering=-1, encoding=None, errors=None, newline=None):
            if path == document and "b" not in mode and encoding in (None, "locale"):
                encoding = "ascii"
            return original_open(path, mode=mode, buffering=buffering, encoding=encoding, errors=errors, newline=newline)

        monkeypatch.setattr(Path, "open", open_with_ascii_default)

    return apply


@pytest.fixture
def run_checker_subprocess(tmp_path, child_process_env):
    def run(script, *args):
        home = tmp_path / "home"
        home.mkdir(exist_ok=True)
        env = child_process_env({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
        return subprocess.run([str(script), *map(str, args)], capture_output=True, text=True, env=env)

    return run


@pytest.fixture
def checker_runner(capsys):
    def bind(main):
        def check(*args):
            arguments = list(map(str, args))
            status = main(arguments)
            stdout, stderr = capsys.readouterr()
            return subprocess.CompletedProcess(arguments, status, stdout, stderr)

        return check

    return bind
