import os
import sys

if __name__ == "__main__":
    sys.path[0] = os.getcwd()

import pytest


class WorkerLimit:
    def __init__(self, maximum):
        self.maximum = maximum

    @pytest.hookimpl(wrapper=True)
    def pytest_cmdline_main(self, config):
        configured = config.option.maxprocesses
        if not configured or configured > self.maximum:
            config.option.maxprocesses = self.maximum
        return (yield)


if __name__ == "__main__":
    limit = WorkerLimit(int(sys.argv.pop(1)))
    raise SystemExit(pytest.main(plugins=[limit]))
