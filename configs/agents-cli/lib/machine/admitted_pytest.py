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
    def __init__(self, *, exact):
        self.exact = exact
        self.reports = []
        self.slow_phases = []

    def pytest_runtest_logreport(self, report):
        is_subtest = isinstance(report, getattr(pytest, "SubtestReport", ()))
        if is_subtest and not report.skipped:
            return
        if report.duration >= 4:
            self.slow_phases.append((report.duration, report.when, report.nodeid))
            self.slow_phases.sort(key=lambda phase: phase[0], reverse=True)
            del self.slow_phases[5:]
        if self.exact and (report.when == "call" or not report.passed):
            self.reports.append((report.nodeid, report.when == "call" and not report.skipped))


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("--case-report-fd", "--phase-report-fd"):
        raise SystemExit(pytest.main(plugins=[Guard()]))
    cases = CaseReports(exact=sys.argv[1] == "--case-report-fd")
    with os.fdopen(int(sys.argv[2]), "w") as output:
        os.set_inheritable(output.fileno(), False)
        status = pytest.main(args=sys.argv[3:], plugins=[Guard(), cases])
        json.dump({"cases": cases.reports, "slow_phases": cases.slow_phases}, output)
    raise SystemExit(status)
