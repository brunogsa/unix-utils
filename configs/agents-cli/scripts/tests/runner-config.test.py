"""Prove the pytest/node test-discovery configuration this repo
ships.

Exercises the repo's own `pytest.ini` plus Node's built-in
`node --test` discovery, both as real subprocesses against
throwaway fixture files, so a regression in either config shows
up here instead of silently de-collecting a suite on the next
`pytest` run.

Run only via pytest, never `python3 <file>` directly: these
tests shell out to `sys.executable -m pytest`, which only
resolves pytest inside the pipx-managed interpreter that
pytest itself launches.

Usage:
  ./run-tests.py <this file>
"""

import fcntl
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from linux_capacity import LINUX_FILE_READS, linux_cpu_files

HARNESS_ROOT = Path(__file__).resolve().parents[2]
PYTEST_INI = HARNESS_ROOT / "pytest.ini"

# The five suites that predate this work's *.test.py convention
# and must keep collecting once python_files also matches the
# new pattern.
PRE_EXISTING_SUITES = [
    "skills/brag/scripts/tests/test_parsers_parity.py",
    "skills/usage-audit/scripts/tests/test_build_usage_viewer.py",
    "skills/usage-audit/scripts/tests/test_claude_usage_report.py",
    "skills/usage-audit/scripts/tests/test_config_change_ledger.py",
    "lib/review/scripts/tests/test_delivered_work_ledger.py",
]

FIXTURE_PY_BODY = "def test_fixture_passes():\n    assert 1 + 1 == 2\n"


def run_fixture_pytest(tmp_path, *extra_args, auto_workers=1):
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q",
         "--basetemp", str(tmp_path / "pytest-tmp"), *extra_args],
        cwd=tmp_path, capture_output=True, text=True,
        env={**os.environ, "PYTEST_XDIST_AUTO_NUM_WORKERS": str(auto_workers)},
    )


def copy_pytest_config(checkout):
    (checkout / "pytest.ini").write_text(PYTEST_INI.read_text())
    (checkout / "conftest.py").write_text((HARNESS_ROOT / "conftest.py").read_text())
    helper = Path("scripts/git_ignored.py")
    for source in (helper, Path("lib/machine/machine_capacity.py")):
        (checkout / source).parent.mkdir(parents=True)
        (checkout / source).write_text((HARNESS_ROOT / source).read_text())


def prepare_worker_probe(checkout):
    checkout.mkdir()
    copy_pytest_config(checkout)
    (checkout / "sample-check.test.py").write_text(FIXTURE_PY_BODY)
    (checkout / "worker_probe.py").write_text(
        "import os\n"
        "import sys\n"
        "from pathlib import Path\n"
        "import pytest\n"
        "Path('probe-started').touch()\n"
        "\n"
        "@pytest.hookimpl(tryfirst=True)\n"
        "def pytest_sessionstart(session):\n"
        "    config = session.config\n"
        "    workers = len(config.getoption('tx'))\n"
        "    print(f'workers: {workers}', flush=True)\n"
        "    print(f'scheduler: {config.getoption(\"dist\")}', flush=True)\n"
        "    if config.option.collectonly:\n"
        "        return\n"
        "    if os.environ.get('HOLD_WORKERS') == '1':\n"
        "        Path('workers-ready.tmp').write_text(str(workers))\n"
        "        Path('workers-ready.tmp').rename('workers-ready')\n"
        "        sys.stdin.readline()\n"
        "    pytest.exit('worker allocation observed', returncode=0)\n"
    )


def worker_probe_command(home, cores, *args, away=None, hold=False):
    env = {**os.environ, "HOME": str(home), "XDG_CACHE_HOME": str(home / "cache"),
           "XDG_STATE_HOME": str(home / "state"), "PYTEST_XDIST_AUTO_NUM_WORKERS": str(cores)}
    for name in ("PYTEST_ADDOPTS", "UNIX_UTILS_AWAY", "HOLD_WORKERS",
                 "UNIX_UTILS_WORKER_SLOTS", "UNIX_UTILS_WORKER_SLOT_DIR",
                 "PYTEST_XDIST_WORKER", "PYTEST_XDIST_WORKER_COUNT", "PYTEST_XDIST_TESTRUNUID"):
        env.pop(name, None)
    if away is not None:
        env["UNIX_UTILS_AWAY"] = away
    if hold:
        env["HOLD_WORKERS"] = "1"
    command = [
        sys.executable, "-c",
        "import os, sys; cores = int(sys.argv[1]); "
        "os.cpu_count = lambda: cores; os.process_cpu_count = lambda: cores; "
        "os.sched_getaffinity = lambda pid: set(range(cores)); "
        "exec(sys.argv[2]); import pytest; sys.exit(pytest.main(sys.argv[3:]))",
        str(cores), LINUX_FILE_READS, "-p", "worker_probe", "-q", "-s", *args,
    ]
    env["FIXTURE_LINUX"] = str(home)
    return command, env


def run_worker_probe(checkout, home, cores, *args, away=None):
    command, env = worker_probe_command(home, cores, *args, away=away)
    return subprocess.run(command, capture_output=True, timeout=15,
                          cwd=checkout, env=env, text=True)


@contextmanager
def hold_worker_probe(checkout, home, cores, *args):
    command, env = worker_probe_command(home, cores, *args, hold=True)
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, cwd=checkout, env=env, text=True) as holder:
        try:
            deadline = time.monotonic() + 10
            ready = checkout / "workers-ready"
            while not ready.exists() and holder.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            if not ready.exists():
                raise AssertionError("first pytest process failed to allocate workers")
            yield ready.read_text()
        finally:
            try:
                stdout, _ = holder.communicate(input="\n", timeout=15)
            except subprocess.TimeoutExpired:
                holder.kill()
                holder.communicate()
                raise
            if holder.returncode != 0:
                raise AssertionError(stdout)


@pytest.mark.parametrize("cores", [1, 2])
@pytest.mark.parametrize("away", ["0", "1"])
@pytest.mark.parametrize("workers", ["-n0", "-n2"])
def test_capacity_admission_refuses_execution_when_two_cpus_cannot_stay_free(tmp_path, cores, away, workers):
    checkout = tmp_path / "checkout"
    prepare_worker_probe(checkout)
    result = run_worker_probe(checkout, tmp_path, cores, workers, away=away)
    assert result.returncode != 0, result.stdout
    assert "workers:" not in result.stdout


def test_capacity_admission_counts_a_serial_run_as_one_worker(tmp_path):
    checkout = tmp_path / "checkout"
    prepare_worker_probe(checkout)
    directory = tmp_path / ".unix-utils-pytest-slots"
    directory.mkdir()
    with hold_worker_probe(checkout, tmp_path, 4, "-n0") as workers:
        assert workers == "0"
        occupied = 0
        for index in range(2):
            with (directory / str(index)).open("a") as seat:
                try:
                    fcntl.flock(seat, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    occupied += 1
        assert occupied == 1


def test_capacity_admission_reports_machine_and_requested_workers_when_suites_overlap(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    prepare_worker_probe(first)
    prepare_worker_probe(second)
    with hold_worker_probe(first, tmp_path, 5, "-n2") as allocated:
        assert allocated == "2"
        result = run_worker_probe(second, tmp_path, 5)
    assert result.returncode == 0, result.stderr
    assert "workers: 1\n" in result.stdout
    assert re.search(
        r"CAPACITY machine_offer=3 task_allowance=3 granted_workers=1 lock_wait_ms=\d+ capacity_wait_ms=\d+",
        result.stderr,
    ), result.stderr


def run_nested_suite(tmp_path, workers, program, *, cores=3, extra_args=()):
    home = tmp_path
    checkout = tmp_path / "checkout"
    prepare_worker_probe(checkout)
    probe = home / "uv"
    probe.write_text(
        f"#!/bin/sh\necho 'HEADROOM=GO mem_avail_mb=2560 min_mem_avail_mb=2048 machine_offer={cores - 2}'\n"
    )
    probe.chmod(0o755)
    (checkout / "sample-check.test.py").write_text(program)
    (home / "sitecustomize.py").write_text(
        LINUX_FILE_READS + f"\nos.cpu_count = os.process_cpu_count = lambda: {cores}\n"
        f"os.sched_getaffinity = lambda pid: set(range({cores}))\n"
    )
    env = dict(os.environ, HOME=str(home), FIXTURE_LINUX=str(home), PYTHONPATH=str(home),
               PATH=f"{home}:{os.environ['PATH']}", PYTEST_ADDOPTS="")
    for name in ("PYTEST_XDIST_WORKER", "PYTEST_XDIST_WORKER_COUNT", "PYTEST_XDIST_TESTRUNUID",
                 "UNIX_UTILS_WORKER_SLOTS", "UNIX_UTILS_WORKER_SLOT_DIR"):
        env.pop(name, None)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-n", str(workers), *extra_args, "sample-check.test.py"],
        cwd=checkout, env=env, capture_output=True, text=True, timeout=15,
    )


@pytest.mark.parametrize("workers", [0, 1], ids=["serial", "xdist"])
def test_capacity_review_nested_command_uses_the_only_slot_held_by_pytest(tmp_path, workers):
    wrapper = HARNESS_ROOT / "scripts/run-with-capacity.py"
    program = (
        "import subprocess, sys\n"
        "def test_nested_command():\n"
        f"    subprocess.run([sys.executable, {str(wrapper)!r}, '--cpu', '1', '--memory-mib', '512',\n"
        "                    '--wait-seconds', '0', '--', sys.executable, '-c', 'print(42)'], check=True)\n"
    )
    result = run_nested_suite(tmp_path, workers, program)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout


def test_capacity_round_two_each_xdist_worker_can_use_only_its_own_cpu(tmp_path):
    wrapper = HARNESS_ROOT / "scripts/run-with-capacity.py"
    program = f"""
import fcntl, os, subprocess, sys
from pathlib import Path

def test_nested_command(worker_id):
    indices = os.environ["UNIX_UTILS_WORKER_SLOTS"].rsplit("/", 1)[-1]
    Path(worker_id + ".slots").write_text(indices)
    with Path("turn").open("a") as turn:
        fcntl.flock(turn, fcntl.LOCK_EX)
        for cpu in ("1", "2"):
            marker = worker_id + "-" + cpu
            result = subprocess.run([
                sys.executable, {str(wrapper)!r}, "--cpu", cpu, "--memory-mib", "512", "--wait-seconds", "0",
                "--", sys.executable, "-c", "import pathlib, sys; pathlib.Path(sys.argv[1]).touch()", marker,
            ], text=True, capture_output=True)
            Path(marker + ".status").write_text(str(result.returncode))
            if cpu == "2" and result.returncode == 2:
                assert "Need 2 free CPU slots" in result.stderr
"""
    result = run_nested_suite(tmp_path, 2, program, cores=4, extra_args=("--dist=each",))
    assert result.returncode == 0, result.stdout + result.stderr
    checkout = tmp_path / "checkout"
    assert {(checkout / f"{worker}.slots").read_text() for worker in ("gw0", "gw1")} == {"0", "1"}
    statuses = {path.name: path.read_text() for path in checkout.glob("gw*.status")}
    assert statuses == {"gw0-1.status": "0", "gw1-1.status": "0", "gw0-2.status": "2", "gw1-2.status": "2"}
    assert {path.name for path in checkout.glob("gw?-?")} == {"gw0-1", "gw1-1"}


class TestPythonLaunchBoundaries:
    def test_standalone_serial_pytest_runs_without_xdist(self, tmp_path):
        copy_pytest_config(tmp_path)
        (tmp_path / "sample-check.test.py").write_text(FIXTURE_PY_BODY)
        result = run_fixture_pytest(tmp_path, "-p", "no:xdist", "-o", "addopts=--import-mode=importlib")

        assert result.returncode == 0, result.stderr
        assert "1 passed" in result.stdout


class TestSharedCapacity:
    @pytest.mark.parametrize(("quota", "placement", "ancestor"), [
        ("400000 100000", "0-10", "max 100000"),
        ("max 100000", "0-1,6-7", "max 100000"),
        ("800000 100000", "0-10", "200000 50000"),
    ], ids=["quota", "placement", "ancestor quota"])
    def test_bound_the_cpu_worker_budget_by_linux_cgroup_quotas_and_cpu_placement(
        self, tmp_path, quota, placement, ancestor,
    ):
        checkout = tmp_path / "checkout"
        prepare_worker_probe(checkout)
        linux_cpu_files(tmp_path, quota=quota, placement=placement, ancestor=ancestor)
        result = run_worker_probe(checkout, tmp_path, 11, "-n", "9")
        assert result.returncode == 0, result.stderr
        assert "workers: 2\n" in result.stdout


def test_keep_the_host_cpu_budget_when_linux_sets_no_tighter_limit(tmp_path):
    checkout = tmp_path / "checkout"
    prepare_worker_probe(checkout)
    linux_cpu_files(tmp_path, quota="max 100000", placement="0-15", ancestor="max 100000")
    result = run_worker_probe(checkout, tmp_path, 5, "-n", "9")
    assert result.returncode == 0, result.stderr
    assert "workers: 3\n" in result.stdout


class TestRunnerConfigHappy(unittest.TestCase):
    def test_should_collect_and_run_a_hyphenated_stem_test_file_under_the_configured_python_files_pattern(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "pytest.ini").write_text(PYTEST_INI.read_text())
            (tmp_path / "sample-check.test.py").write_text(FIXTURE_PY_BODY)

            result = run_fixture_pytest(tmp_path)

            self.assertEqual(
                result.returncode, 0,
                msg=f"hyphenated-stem fixture did not pass:\n{result.stdout}{result.stderr}")
            self.assertIn("1 passed", result.stdout)

    def test_should_allocate_the_floor_of_three_quarters_of_logical_cpus_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            checkout = tmp_path / "checkout"
            home = tmp_path / "home"
            home.mkdir()
            prepare_worker_probe(checkout)

            for cores, away, expected_workers in ((11, None, 8), (4, None, 2), (11, "true", 8)):
                with self.subTest(cores=cores, away=away):
                    result = run_worker_probe(checkout, home, cores, away=away)

                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(f"workers: {expected_workers}\n", result.stdout, result.stdout + result.stderr)
                    self.assertIn("scheduler: worksteal\n", result.stdout)

    def test_should_reserve_two_logical_cpus_when_away_mode_is_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            checkout = tmp_path / "checkout"
            home = tmp_path / "home"
            home.mkdir()
            prepare_worker_probe(checkout)

            for cores, expected_workers in ((11, 9), (3, 1)):
                with self.subTest(cores=cores):
                    result = run_worker_probe(checkout, home, cores, away="1")

                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(f"workers: {expected_workers}\n", result.stdout, result.stdout + result.stderr)

    def test_should_respect_an_explicit_worker_count_up_to_the_shared_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            checkout = tmp_path / "checkout"
            home = tmp_path / "home"
            home.mkdir()
            prepare_worker_probe(checkout)

            for requested, expected in ((9, 8), (3, 3), (0, 0)):
                with self.subTest(requested=requested):
                    result = run_worker_probe(checkout, home, 11, "-n", str(requested))

                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(f"workers: {expected}\n", result.stdout, result.stdout + result.stderr)

    def test_should_share_available_workers_across_checkouts_and_release_them_on_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            first = tmp_path / "first"
            second = tmp_path / "second"
            home = tmp_path / "home"
            home.mkdir()
            prepare_worker_probe(first)
            prepare_worker_probe(second)
            with hold_worker_probe(first, home, 11, "-n", "3") as allocated:
                self.assertEqual(allocated, "3")

                concurrent = run_worker_probe(second, home, 11)
                self.assertEqual(concurrent.returncode, 0, concurrent.stdout + concurrent.stderr)
                self.assertIn("workers: 5\n", concurrent.stdout, concurrent.stdout + concurrent.stderr)

            released = run_worker_probe(second, home, 11)
            self.assertEqual(released.returncode, 0, released.stdout + released.stderr)
            self.assertIn("workers: 8\n", released.stdout, released.stdout + released.stderr)

    def test_should_discover_tests_while_all_worker_slots_are_occupied(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            first = tmp_path / "first"
            second = tmp_path / "second"
            home = tmp_path / "home"
            home.mkdir()
            prepare_worker_probe(first)
            prepare_worker_probe(second)
            with hold_worker_probe(first, home, 3) as allocated:
                self.assertEqual(allocated, "1")

                result = run_worker_probe(second, home, 3, "--collect-only")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("sample-check.test.py::test_fixture_passes", result.stdout)

    def test_should_wait_for_a_slot_when_all_workers_are_occupied(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tmp_path = Path(tmp.name)
        first = tmp_path / "first"
        second = tmp_path / "second"
        home = tmp_path / "home"
        home.mkdir()
        prepare_worker_probe(first)
        prepare_worker_probe(second)
        waiter = None

        try:
            with hold_worker_probe(first, home, 3) as allocated:
                self.assertEqual(allocated, "1")
                command, env = worker_probe_command(home, 3)
                waiter = subprocess.Popen(command, stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, cwd=second, env=env, text=True)
                deadline = time.monotonic() + 10
                while not (second / "probe-started").exists() and waiter.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue((second / "probe-started").exists())
                with self.assertRaises(subprocess.TimeoutExpired):
                    waiter.wait(timeout=0.5)

            stdout, _ = waiter.communicate(timeout=15)
            self.assertEqual(waiter.returncode, 0, stdout)
            self.assertIn("workers: 1\n", stdout)
        finally:
            if waiter is not None and waiter.poll() is None:
                waiter.kill()
                waiter.communicate()

    def test_should_collect_and_run_a_suffix_named_test_file_under_the_configured_python_files_pattern(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "pytest.ini").write_text(PYTEST_INI.read_text())
            (tmp_path / "sample_check_test.py").write_text(FIXTURE_PY_BODY)

            result = run_fixture_pytest(tmp_path, "-n", "0")

            self.assertEqual(
                result.returncode, 0,
                msg=f"suffix-named fixture did not pass:\n{result.stdout}{result.stderr}")
            self.assertIn("1 passed", result.stdout)

    def test_should_collect_and_run_a_stem_test_js_file_under_node_test_with_no_added_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tests_dir = tmp_path / "tests"
            tests_dir.mkdir()
            (tests_dir / "sample-check.test.js").write_text(
                "const { test } = require('node:test');\n"
                "const assert = require('node:assert');\n"
                "test('fixture passes', () => { assert.strictEqual(1 + 1, 2); });\n"
            )

            # No path argument: node --test discovers
            # files by name - **/*.test.js by default -
            # not by directory, wherever they sit under cwd.
            #
            # Passing "tests/" makes node require() it as
            # a single module path, failing with
            # MODULE_NOT_FOUND - the opposite of "no added
            # configuration" this test is proving.
            result = subprocess.run(
                ["node", "--test"],
                cwd=tmp_path, capture_output=True, text=True,
            )

            self.assertEqual(
                result.returncode, 0,
                msg=f"node --test did not discover the fixture:\n{result.stdout}{result.stderr}")
            self.assertIn("# pass 1", result.stdout)

    def test_should_list_each_pre_existing_suite_as_a_path_that_resolves_under_the_repo_root(self):
        for suite in PRE_EXISTING_SUITES:
            self.assertTrue(
                (HARNESS_ROOT / suite).is_file(),
                msg=f"{suite} does not resolve to a real file under "
                    f"{HARNESS_ROOT} - PRE_EXISTING_SUITES entries must be "
                    f"harness-relative paths, not substrings")

    def test_should_still_list_all_five_pre_existing_test_prefixed_suites_after_the_config_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "--collect-only", "-q",
                 "--basetemp", str(Path(tmp) / "pytest-tmp")],
                cwd=HARNESS_ROOT, capture_output=True, text=True,
            )

        self.assertEqual(
            result.returncode, 0,
            msg=f"harness collection failed:\n{result.stdout}{result.stderr}")

        for suite in PRE_EXISTING_SUITES:
            self.assertIn(
                f"{suite}::", result.stdout,
                msg=f"{suite} collected no tests - the "
                    f"python_files config de-collected a pre-existing suite")


class TestAssertionIntrospection(unittest.TestCase):
    def test_should_show_both_operands_of_a_failed_comparison_in_a_dotted_stem_test_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            copy_pytest_config(tmp_path)
            (tmp_path / "sample-check.test.py").write_text(
                "def test_mismatch():\n"
                "    expected_total = 1058\n"
                "    assert expected_total == 2\n"
            )

            result = run_fixture_pytest(tmp_path, "-n", "0")

            self.assertIn(
                "assert 1058 == 2", result.stdout,
                msg=f"bare AssertionError, no rewritten operands:\n{result.stdout}")


class TestExplicitSuiteSelection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.checkout = Path(tmp.name) / "checkout"
        prepare_worker_probe(self.checkout)
        self.suites = Path("selection_cases")
        suite_dir = self.checkout / self.suites
        suite_dir.mkdir()
        (suite_dir / "first.test.py").write_text(FIXTURE_PY_BODY)
        (suite_dir / "second.test.py").write_text(FIXTURE_PY_BODY)

    def test_should_collect_distinct_suites_in_the_requested_order(self):
        first = self.suites / "first.test.py"
        second = self.suites / "second.test.py"

        result = run_fixture_pytest(
            self.checkout, "-n", "0", "--collect-only", str(second), str(first))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        collected = [line for line in result.stdout.splitlines() if line.startswith(f"{self.suites}/")]
        self.assertEqual(collected, [f"{second}::test_fixture_passes", f"{first}::test_fixture_passes"])

    def test_should_repeat_a_suite_in_order_when_asked_to_keep_duplicates(self):
        first = self.suites / "first.test.py"
        second = self.suites / "second.test.py"

        result = run_fixture_pytest(
            self.checkout, "-n", "0", "--collect-only", "--keep-duplicates", str(second), str(first), str(second))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        collected = [line for line in result.stdout.splitlines() if line.startswith(f"{self.suites}/")]
        self.assertEqual(collected, [
            f"{second}::test_fixture_passes",
            f"{first}::test_fixture_passes",
            f"{second}::test_fixture_passes",
        ])

    def test_should_fail_collection_when_an_explicit_suite_cannot_be_imported(self):
        broken = self.suites / "broken.test.py"
        (self.checkout / broken).write_text("raise RuntimeError('broken suite import')\n")

        result = run_fixture_pytest(
            self.checkout, "-n", "0", "--collect-only", str(self.suites / "first.test.py"), str(broken))

        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("RuntimeError: broken suite import", result.stdout)


class TestRunnerConfigCorner(unittest.TestCase):
    def test_should_raise_no_module_import_error_for_a_hyphenated_test_stem_under_importlib_import_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "pytest.ini").write_text(PYTEST_INI.read_text())
            (tmp_path / "another-sample.test.py").write_text(FIXTURE_PY_BODY)

            result = run_fixture_pytest(tmp_path, "-n", "0")

            combined_output = result.stdout + result.stderr
            self.assertEqual(
                result.returncode, 0,
                msg="hyphenated stem failed under importlib:"
                    f"\n{combined_output}")
            self.assertNotIn("ModuleNotFoundError", combined_output)
            self.assertNotIn("import file mismatch", combined_output)
