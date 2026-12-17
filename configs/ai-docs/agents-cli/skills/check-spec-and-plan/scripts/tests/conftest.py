import subprocess

import pytest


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
