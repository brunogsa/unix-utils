import os
import subprocess

import pytest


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
