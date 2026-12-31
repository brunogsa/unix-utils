import json
import os
import sys
from pathlib import Path

import pytest


class Guard:
    def pytest_configure(self, config):
        expected = str(Path.cwd() / "conftest.py")
        hooks = config.pluginmanager.hook.pytest_cmdline_main.get_hookimpls()
        has_admission = any(hook.plugin_name == expected for hook in hooks)
        if not has_admission:
            raise pytest.UsageError(f"Worker admission requires the pytest hook in {expected}")


class CaseReports:
    def __init__(self):
        self.reports = []

    def pytest_runtest_logreport(self, report):
        is_subtest = isinstance(report, getattr(pytest, "SubtestReport", ()))
        if is_subtest and not report.skipped:
            return
        if report.when == "call" or not report.passed:
            self.reports.append((report.nodeid, report.when == "call" and not report.skipped))


if __name__ == "__main__":
    if sys.argv[1:2] != ["--case-report-fd"]:
        raise SystemExit(pytest.main(plugins=[Guard()]))
    cases = CaseReports()
    with os.fdopen(int(sys.argv[2]), "w") as output:
        os.set_inheritable(output.fileno(), False)
        status = pytest.main(args=sys.argv[3:], plugins=[Guard(), cases])
        json.dump(cases.reports, output)
    raise SystemExit(status)
