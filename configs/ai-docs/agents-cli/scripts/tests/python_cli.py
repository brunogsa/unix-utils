import io
import os
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import patch

import pytest


def text_stream(text=""):
    return io.TextIOWrapper(io.BytesIO(text.encode("utf-8")), encoding="utf-8", write_through=True)


def run_main(script):
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exit_request:
        if isinstance(exit_request.code, int):
            return exit_request.code
        if exit_request.code is not None:
            print(exit_request.code, file=sys.stderr)
            return 1
    return 0


def run_python_cli(*argv, stdin="", env=None, cwd=None, merge_stderr=False):
    script = argv[0]
    command = list(map(str, argv))
    environment = os.environ.copy() if env is None else env
    with (
        pytest.MonkeyPatch.context() as scope,
        patch.dict(os.environ, environment, clear=True),
        text_stream(stdin) as source,
        text_stream() as stdout,
        text_stream() as stderr,
    ):
        if cwd is not None:
            scope.chdir(cwd)
        scope.setattr(tempfile, "tempdir", None)
        scope.setattr(sys, "path", [str(script.parent), *sys.path])
        scope.setattr(sys, "argv", command.copy())
        scope.setattr(sys, "stdin", source)
        scope.setattr(sys, "stdout", stdout)
        scope.setattr(sys, "stderr", stdout if merge_stderr else stderr)
        status = run_main(script)
        output = stdout.buffer.getvalue().decode("utf-8")
        errors = None if merge_stderr else stderr.buffer.getvalue().decode("utf-8")
    return subprocess.CompletedProcess(command, status, output, errors)
