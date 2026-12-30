import io
import os
import runpy
import subprocess
import sys
from unittest.mock import patch

import pytest


def run_hook_in_process(script, stdin, *, cwd, env, capsys):
    with pytest.MonkeyPatch.context() as scope, patch.dict(os.environ, env, clear=True):
        scope.chdir(cwd)
        scope.syspath_prepend(str(script.parent))
        scope.setattr(sys, "stdin", io.StringIO(stdin))
        module = runpy.run_path(str(script))
        status = module["main"]([])
    output = capsys.readouterr()
    return subprocess.CompletedProcess([str(script)], status, output.out, output.err)
