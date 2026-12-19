import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def use_ascii_default_for_document(monkeypatch):
    def apply(document):
        original_read_text = Path.read_text

        def read_text_with_ascii_default(path, encoding=None, errors=None, **options):
            if path == document and encoding in (None, "locale"):
                encoding = "ascii"
            return original_read_text(path, encoding=encoding, errors=errors, **options)

        monkeypatch.setattr(Path, "read_text", read_text_with_ascii_default)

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


@pytest.fixture
def checker_from_spec(monkeypatch, checker_runner):
    def load(spec, *, cli_path=None):
        assert spec is not None and spec.loader is not None
        checker = importlib.util.module_from_spec(spec)
        if cli_path is not None:
            checker.__file__ = str(cli_path)
        with monkeypatch.context() as context:
            context.setattr(sys, "path", sys.path.copy())
            spec.loader.exec_module(checker)
        return checker_runner(checker.main)

    return load
