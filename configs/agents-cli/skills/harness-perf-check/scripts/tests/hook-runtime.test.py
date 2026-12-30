import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from perf_check_support import AGENTS_CLI_DIR, CHECK_SCRIPT, run_python_cli

RUNNER = AGENTS_CLI_DIR / "scripts" / "run-fast-checks.py"
CHECKS = ("python", "ruff", "size", "density", "bullet-structure", "bash")
MODES = ("single-core", "parallel")
LIMIT_NS = 4_000_000_000


def passed_hook(mode):
    first_ms = 110 if mode == "single-core" else 210
    return {
        "elapsed_ms": 580 if mode == "single-core" else 230,
        "checks": {
            name: {"status": "passed", "elapsed_ms": first_ms + index}
            for index, name in enumerate(CHECKS)
        },
        "deferred": [],
        "tree": "a" * 40,
        "base": "b" * 40,
        "checkout": "fixture",
        "policy": "c" * 64,
        "tools": {"ruff": "ruff 0.14.0"},
    }


def read_staged_fixture(run, cwd, env):
    def git(*args):
        return run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout

    assert Path(git("rev-parse", "--show-toplevel").strip()).resolve() == cwd.resolve()
    paths = git("diff", "--cached", "--name-only").splitlines()
    staged = {path: git("show", f":{path}") for path in paths}
    sources = [source for path, source in staged.items() if path.endswith(".py")]
    docs = [doc for path, doc in staged.items() if path.endswith(".md")]
    assert any("def " in source and "return " in source for source in sources)
    assert any(re.search(r"^  +[-*] ", doc, re.MULTILINE) for doc in docs)
    return staged


@pytest.fixture
def staged_files():
    return {}


@pytest.fixture
def audit(monkeypatch, fake_home, tmp_path, staged_files):
    monkeypatch.syspath_prepend(str(CHECK_SCRIPT.parent))
    from perf_check import report, runtime

    real_run = subprocess.run
    calls = []
    suites = []
    now = 1_000_000_000
    environment = dict(os.environ, HOME=str(fake_home), TMPDIR=str(tmp_path))
    for key in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        environment[key] = str(tmp_path / key)

    def run(*args, mode="parallel", payload=None, parallel_ns=LIMIT_NS, exit_code=0, missing=False):
        def execute(command, **kwargs):
            nonlocal now
            cwd = Path(kwargs["cwd"])
            env = kwargs.get("env", os.environ)
            assert cwd.resolve().is_relative_to(tmp_path.resolve())
            for key in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
                assert env.get(key) != environment[key]
            if Path(command[0]).name == "git":
                return real_run(command, **kwargs)
            single = "--single-core" in command
            expected = [sys.executable, "-I", str(RUNNER), "--staged"]
            assert list(map(str, command)) == expected + (["--single-core"] if single else [])
            current = "single-core" if single else "parallel"
            staged_files[current] = read_staged_fixture(real_run, cwd, env)
            calls.append(current)
            now += 6_000_000_000 if single else parallel_ns
            if current == mode and missing:
                raise FileNotFoundError(str(RUNNER))
            data = payload if current == mode and payload is not None else passed_hook(current)
            output = data if isinstance(data, str) else json.dumps(data)
            return subprocess.CompletedProcess(command, exit_code if current == mode else 0, output, "")

        monkeypatch.setattr(report, "run_report", lambda targets: 0)
        monkeypatch.setattr(runtime, "check_runtime", lambda repo, baseline: suites.append(repo) or 0)
        monkeypatch.setattr(subprocess, "run", execute)
        monkeypatch.setattr(time, "monotonic_ns", lambda: now)
        result = run_python_cli(CHECK_SCRIPT, *args, env=environment, merge_stderr=True)
        return result.returncode, result.stdout.lower(), calls, suites

    return run


def has_verdict(output, mode, verdict, *details):
    return any(
        mode in line and re.search(rf"\b{verdict}\b", line) and all(detail in line for detail in details)
        for line in output.splitlines()
    )


@pytest.mark.parametrize("args", [(), (str(AGENTS_CLI_DIR.parents[1]),), (str(AGENTS_CLI_DIR),)])
def test_personal_and_checkout_audits_measure_both_hooks_and_the_suite(audit, args):
    status, output, calls, suites = audit(*args)

    assert sorted(calls) == sorted(MODES)
    assert suites == [AGENTS_CLI_DIR]
    assert status == 0
    assert has_verdict(output, "parallel", "ok", "4000") or has_verdict(output, "parallel", "ok", "4.0")
    for index, name in enumerate(CHECKS):
        assert has_verdict(output, "single-core", "ok", name, str(110 + index))


@pytest.mark.parametrize("mode", MODES)
def test_fixture_coverage_stages_a_bash_command_and_reports_its_timing(audit, staged_files, mode):
    payload = passed_hook(mode)
    payload["checks"]["bash"]["elapsed_ms"] = 317

    status, output, *_ = audit(mode=mode, payload=payload)

    scripts = [source for path, source in staged_files[mode].items() if path.endswith(".sh")]
    assert any(re.search(r"^\s*[^#\s]", source, re.MULTILINE) for source in scripts), scripts
    assert status == 0
    assert f"{mode} bash ok: 317ms" in output.splitlines()


@pytest.mark.parametrize("mode", MODES)
def test_fixture_coverage_names_the_mode_missing_a_bash_result(audit, mode):
    payload = passed_hook(mode)
    del payload["checks"]["bash"]

    status, output, *_ = audit(mode=mode, payload=payload)

    assert status == 1
    assert has_verdict(output, mode, "over", "bash")


@pytest.mark.parametrize("mode", MODES)
def test_fixture_coverage_exercises_lizard_on_long_python_within_the_code_budget(
    audit, staged_files, mode, tmp_path, monkeypatch,
):
    monkeypatch.syspath_prepend(str(AGENTS_CLI_DIR / "scripts"))
    from quality_metrics.declaration import is_test_file
    from quality_metrics.size import FILE_LINES_LIMIT, LIZARD_FILE_NCSS

    real_run = subprocess.run
    audit()

    candidates = [
        source for path, source in staged_files[mode].items()
        if path.endswith(".py") and not is_test_file(Path(path)) and len(source.splitlines()) > FILE_LINES_LIMIT
    ]
    assert candidates, mode
    counts = []
    for source in candidates:
        staged_copy = tmp_path / "staged.py"
        staged_copy.write_text(source)
        result = real_run(["lizard", "--xml", str(staged_copy)], capture_output=True, text=True, check=True)
        match = LIZARD_FILE_NCSS.search(result.stdout)
        assert match, result.stdout
        counts.append(int(match.group(1)))
    assert any(0 < count <= FILE_LINES_LIMIT for count in counts), counts


@pytest.mark.parametrize("duration", [0, LIMIT_NS + 1])
def test_parallel_hook_requires_positive_wall_time_at_most_four_seconds(audit, duration):
    status, output, *_ = audit(parallel_ns=duration)

    assert status == 1
    assert has_verdict(output, "parallel", "over")


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("elapsed_ms, expected, verdict", [(3999.999, 0, "ok"), (4000, 1, "over")])
def test_each_check_must_finish_strictly_under_four_seconds(audit, mode, elapsed_ms, expected, verdict):
    payload = passed_hook(mode)
    payload["checks"]["density"]["elapsed_ms"] = elapsed_ms
    payload["elapsed_ms"] = 5500 if mode == "single-core" else 4000

    status, output, *_ = audit(mode=mode, payload=payload)

    measured = has_verdict(output, mode, verdict, "density", str(elapsed_ms))
    assert (status, measured) == (expected, True), (mode, elapsed_ms, verdict, output)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("problem", ["missing", "failed", "deferred", "error", "deferred list"])
def test_audit_names_each_incomplete_or_unsuccessful_check(audit, mode, problem):
    payload = passed_hook(mode)
    if problem == "missing":
        del payload["checks"]["ruff"]
    elif problem == "deferred list":
        payload["deferred"] = ["ruff"]
    else:
        payload["checks"]["ruff"]["status"] = problem

    status, output, *_ = audit(mode=mode, payload=payload)

    assert status == 1
    assert has_verdict(output, mode, "over", "ruff")


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("value", [None, -1, True, "102", float("nan"), float("inf")])
def test_audit_identifies_checks_with_missing_or_invalid_timing(audit, mode, value):
    payload = passed_hook(mode)
    check = payload["checks"]["bullet-structure"]
    if value is None:
        del check["elapsed_ms"]
    else:
        check["elapsed_ms"] = value

    status, output, *_ = audit(mode=mode, payload=payload)

    assert status == 1
    assert has_verdict(output, mode, "over", "bullet-structure")


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("options", [{"payload": "{"}, {"missing": True}, {"exit_code": 1}])
def test_audit_names_the_hook_mode_when_the_runner_fails(audit, mode, options):
    status, output, *_ = audit(mode=mode, **options)

    assert status == 1
    assert has_verdict(output, mode, "over")
