import os
import sys
from importlib import import_module
from pathlib import Path

if __name__ == "__main__":
    sys.path[0] = os.getcwd()
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import pytest


class WorkerLimit:
    def __init__(self, maximum):
        self.maximum = maximum

    @pytest.hookimpl(wrapper=True)
    def pytest_cmdline_main(self, config):
        if config.option.tx:
            raise pytest.UsageError("Use -n to request local pytest workers")
        configured = config.option.maxprocesses
        if not configured or configured > self.maximum:
            config.option.maxprocesses = self.maximum
        return (yield)


if __name__ == "__main__":
    capacity = import_module("machine.machine_capacity")
    indices, _ = capacity.task_slots(capacity.slot_directory(), capacity.worker_budget())
    if not indices:
        raise SystemExit("No reserved pytest worker fits the current CPU budget")
    limit = WorkerLimit(min(int(sys.argv.pop(1)), len(indices)))
    raise SystemExit(pytest.main(plugins=[limit]))
