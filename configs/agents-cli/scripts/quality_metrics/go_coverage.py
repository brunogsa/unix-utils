"""Go coverage: `go test` writes a profile that gcov2lcov turns
into the lcov report."""

import tempfile
from pathlib import Path

from quality_metrics.coverage_result import RED_BUILD, read_produced_lcov, report_start_ns
from quality_metrics.tools import run_command

GO_TEST_COMMAND = ["go", "test", "./..."]


def collect_go(repo_dir):
    with tempfile.TemporaryDirectory() as data_dir:
        profile = Path(data_dir) / "cover.out"
        test_run = run_command(
            [*GO_TEST_COMMAND, f"-coverprofile={profile}"], cwd=repo_dir
        )
        if test_run.returncode != 0:
            return RED_BUILD
        lcov_file = Path(data_dir) / "lcov.info"
        started_ns = report_start_ns(lcov_file)
        run_command(
            ["gcov2lcov", f"-infile={profile}", f"-outfile={lcov_file}"],
            cwd=repo_dir,
        )
        return read_produced_lcov(lcov_file=lcov_file, repo_dir=repo_dir, started_ns=started_ns)
