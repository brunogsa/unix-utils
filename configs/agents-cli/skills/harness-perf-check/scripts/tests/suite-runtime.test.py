import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

from perf_check_support import AGENTS_CLI_DIR, CHECK_SCRIPT, new_fixture, run_python_cli


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.syspath_prepend(str(CHECK_SCRIPT.parent))
    from perf_check import runtime

    return runtime


@dataclass(frozen=True, kw_only=True)
class Baseline:
    sample: float | str | None = 121.2
    workers: int = 9
    machine: dict | None = None
    missing: bool = False


@pytest.fixture
def measure(runtime, tmp_path, monkeypatch, capsys):
    repo = tmp_path / "unix-utils"
    repo.mkdir()
    baselines = tmp_path / "suite-baselines.json"

    def run(*, elapsed=150.0, workers=9, counts="17 passed, 0 failed, 0 skipped, 0 errors",
            returncode=0, baseline=Baseline()):
        if not baseline.missing:
            baselines.write_text(json.dumps({
                "machine": runtime.machine_identity() if baseline.machine is None else baseline.machine,
                "samples": {
                    str(baseline.workers): {"seconds": baseline.sample, "commit": "a" * 40},
                    "8": {"seconds": 1000, "commit": "b" * 40},
                },
            }))
        start = 1_000_000_000
        now = start

        def execute(command, **kwargs):
            nonlocal now
            assert command == [str(repo / "run-tests.py")]
            assert Path(kwargs["cwd"]) == repo
            now += round(elapsed * 1_000_000_000)
            worker_line = f"xdist: {workers} workers, 17 items\n" if workers else ""
            summary = f"pytest: {counts}\n" if counts else ""
            output = worker_line + summary
            return subprocess.CompletedProcess(command, returncode, output, "")

        with monkeypatch.context() as patch:
            patch.setattr(subprocess, "run", execute)
            patch.setattr(time, "monotonic_ns", lambda: now)
            status = runtime.check_runtime(repo, baselines)
        output = capsys.readouterr()
        return status, output.out + output.err

    return run


@pytest.mark.parametrize("elapsed", [0, -0.000000001])
def test_a_passing_suite_requires_a_positive_duration(measure, elapsed):
    status, output = measure(elapsed=elapsed)

    assert status == 1
    assert "positive finite duration" in output


def test_a_passing_suite_can_finish_in_one_nanosecond(measure):
    status, output = measure(elapsed=0.000000001)

    assert status == 0
    assert "OK" in output


@pytest.mark.parametrize(("elapsed", "expected"), [(150.0, 0), (151.5, 1), (152.0, 1)])
def test_suite_must_finish_strictly_below_125_percent_of_its_worker_baseline(measure, elapsed, expected):
    status, output = measure(elapsed=elapsed)

    assert status == expected
    for value in ("9", "121.2", str(elapsed), "151.5", "%"):
        assert value in output
    assert ("OK" if expected == 0 else "OVER") in output


@pytest.mark.parametrize(("elapsed", "expected"), [(124.99, 0), (124.999, 0), (125, 1), (125.01, 1)])
def test_the_runtime_limit_uses_the_unrounded_duration(measure, elapsed, expected):
    status, output = measure(baseline=Baseline(sample=100), elapsed=elapsed)

    assert status == expected
    assert ("OK" if expected == 0 else "OVER") in output


@pytest.mark.parametrize("elapsed,expected,status", [
    (787.094430259, 0, "OK"),
    (787.094430260, 1, "OVER"),
    (787.094430261, 1, "OVER"),
])
def test_one_worker_must_finish_at_least_one_nanosecond_below_the_exact_limit(measure, elapsed, expected, status):
    baseline = Baseline(workers=1, sample=629.675544208)
    code, output = measure(workers=1, baseline=baseline, elapsed=elapsed)

    assert code == expected
    assert status in output


@pytest.mark.parametrize(("workers", "expected"), [(1, 0), (11, 0), (12, 1)])
def test_only_one_through_eleven_workers_qualify_even_with_a_matching_sample(measure, workers, expected):
    status, output = measure(workers=workers, baseline=Baseline(workers=workers))

    assert status == expected
    assert str(workers) in output


@pytest.mark.parametrize("field", ["os", "arch", "cpu", "logical_cores"])
def test_an_unknown_machine_cannot_match_an_equally_incomplete_baseline(runtime, monkeypatch, measure, field):
    identity = runtime.machine_identity()
    identity[field] = None
    monkeypatch.setattr(runtime, "machine_identity", lambda: identity)

    status, output = measure()

    assert status == 1
    assert "machine" in output.lower()


@pytest.mark.parametrize("sample", [None, -1, 0, "invalid", True, float("nan"), float("inf")])
def test_invalid_baseline_cannot_pass_the_runtime_gate(measure, sample):
    status, _ = measure(baseline=Baseline(sample=sample))

    assert status != 0


@pytest.mark.parametrize("options", [
    {"baseline": Baseline(missing=True)},
    {"baseline": Baseline(machine={"cpu": "incompatible"})},
    {"workers": 7},
])
def test_runtime_gate_requires_a_baseline_for_the_current_machine_and_actual_worker_count(measure, options):
    status, _ = measure(**options)

    assert status != 0


@pytest.mark.parametrize("options", [
    {"returncode": 1},
    {"workers": 0},
    {"counts": ""},
    {"counts": "17 passed"},
    {"counts": "17 passed, 0 failed, 0 skipped, 0 errors\npytest: 17 passed, 0 failed, 0 skipped, 0 errors"},
    {"counts": "0 passed, 0 failed, 0 skipped, 0 errors"},
    {"counts": "16 passed, 0 failed, 1 skipped, 0 errors"},
    {"counts": "16 passed, 1 failed, 0 skipped, 0 errors"},
    {"counts": "16 passed, 0 failed, 0 skipped, 1 errors"},
    {"counts": "16 passed, 0 failed, 0 skipped, 0 errors"},
])
def test_failed_or_incomplete_suites_cannot_pass_the_runtime_gate(measure, options):
    status, _ = measure(**options)

    assert status != 0


@pytest.mark.parametrize("user_mode", [True, False])
def test_perf_check_applies_runtime_verdict_in_user_and_unix_utils_repo_modes(
    runtime, monkeypatch, fake_home, user_mode,
):
    from perf_check import report

    baselines = AGENTS_CLI_DIR / "skills" / "harness-perf-check" / "suite-baselines.json"
    assert baselines.is_file()
    calls = []

    def check_runtime(actual_repo, actual_baselines):
        calls.append((actual_repo, actual_baselines))
        return 1

    monkeypatch.setattr(runtime, "check_runtime", check_runtime)
    monkeypatch.setattr(report, "run_report", lambda targets: 0)
    args = [] if user_mode else [str(AGENTS_CLI_DIR)]
    result = run_python_cli(CHECK_SCRIPT, *args, env={**os.environ, "HOME": str(fake_home)})

    assert result.returncode == 1
    assert calls == [(AGENTS_CLI_DIR, baselines)]


def test_perf_check_of_an_unrelated_repo_does_not_run_unix_utils_suite(
    runtime, monkeypatch, fake_home, tmp_path,
):
    from perf_check import report

    monkeypatch.setattr(runtime, "check_runtime", lambda *_: pytest.fail("unexpected suite run"))
    monkeypatch.setattr(report, "run_report", lambda targets: 0)
    target = new_fixture(tmp_path, "# Project\n")
    result = run_python_cli(CHECK_SCRIPT, str(target), env={**os.environ, "HOME": str(fake_home)})

    assert result.returncode == 0
