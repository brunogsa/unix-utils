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

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# This file sits at configs/ai-docs/agents-cli/scripts/tests/,
# so the repo root is five parents up: tests -> scripts ->
# agents-cli -> ai-docs -> configs -> repo root.
REPO_ROOT = Path(__file__).resolve().parents[5]
PYTEST_INI = REPO_ROOT / "pytest.ini"

# The five suites that predate this work's *.test.py convention
# and must keep collecting once python_files also matches the
# new pattern.
PRE_EXISTING_SUITES = [
    "configs/ai-docs/agents-cli/skills/brag/scripts/tests/test_parsers_parity.py",
    "configs/ai-docs/agents-cli/skills/usage-audit/scripts/tests/test_build_usage_viewer.py",
    "configs/ai-docs/agents-cli/skills/usage-audit/scripts/tests/test_claude_usage_report.py",
    "configs/ai-docs/agents-cli/skills/usage-audit/scripts/tests/test_config_change_ledger.py",
    "configs/ai-docs/agents-cli/lib/review/scripts/tests/test_delivered_work_ledger.py",
]

FIXTURE_PY_BODY = "def test_fixture_passes():\n    assert 1 + 1 == 2\n"


def run_fixture_pytest(tmp_path, *extra_args, auto_workers=1):
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q",
         "--basetemp", str(tmp_path / "pytest-tmp"), *extra_args],
        cwd=tmp_path, capture_output=True, text=True,
        env={**os.environ, "PYTEST_XDIST_AUTO_NUM_WORKERS": str(auto_workers)},
    )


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

    def test_should_cap_automatically_selected_workers_at_four(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "pytest.ini").write_text(PYTEST_INI.read_text())
            (tmp_path / "sample-check.test.py").write_text(FIXTURE_PY_BODY)
            (tmp_path / "conftest.py").write_text(
                "def pytest_configure(config):\n"
                "    print('workers:', len(config.getoption('tx')))\n"
                "    print('scheduler:', config.getoption('dist'))\n"
            )

            for detected_cpus, expected_workers in ((2, 2), (32, 4)):
                with self.subTest(detected_cpus=detected_cpus):
                    result = run_fixture_pytest(
                        tmp_path, "--collect-only", "-s", auto_workers=detected_cpus,
                    )

                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(f"workers: {expected_workers}\n", result.stdout)
                    self.assertIn("scheduler: worksteal\n", result.stdout)
                    self.assertIn("sample-check.test.py::test_fixture_passes", result.stdout)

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
                (REPO_ROOT / suite).is_file(),
                msg=f"{suite} does not resolve to a real file under "
                    f"{REPO_ROOT} - PRE_EXISTING_SUITES entries must be "
                    f"repo-root-relative paths, not substrings")

    def test_should_still_list_all_five_pre_existing_test_prefixed_suites_after_the_config_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "--collect-only", "-q",
                 "--basetemp", str(Path(tmp) / "pytest-tmp")],
                cwd=REPO_ROOT, capture_output=True, text=True,
            )

        self.assertEqual(
            result.returncode, 0,
            msg=f"repo-root collection failed:\n{result.stdout}{result.stderr}")

        for suite in PRE_EXISTING_SUITES:
            self.assertIn(
                f"{suite}::", result.stdout,
                msg=f"{suite} collected no tests - the "
                    f"python_files config de-collected a pre-existing suite")


class TestAssertionIntrospection(unittest.TestCase):
    def test_should_show_both_operands_of_a_failed_comparison_in_a_dotted_stem_test_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "pytest.ini").write_text(PYTEST_INI.read_text())
            conftest = REPO_ROOT / "conftest.py"
            if conftest.is_file():
                (tmp_path / "conftest.py").write_text(conftest.read_text())
                helper = REPO_ROOT / "configs/ai-docs/agents-cli/scripts/git_ignored.py"
                helper_copy = tmp_path / "configs/ai-docs/agents-cli/scripts/git_ignored.py"
                helper_copy.parent.mkdir(parents=True)
                helper_copy.write_text(helper.read_text())
            (tmp_path / "sample-check.test.py").write_text(
                "def test_mismatch():\n"
                "    expected_total = 1058\n"
                "    assert expected_total == 2\n"
            )

            result = run_fixture_pytest(tmp_path, "-n", "0")

            self.assertIn(
                "assert 1058 == 2", result.stdout,
                msg=f"bare AssertionError, no rewritten operands:\n{result.stdout}")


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
