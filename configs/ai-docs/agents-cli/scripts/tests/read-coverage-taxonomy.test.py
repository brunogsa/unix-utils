"""Blackbox tests for the extensionless read-coverage-taxonomy
command.

Each test runs the real command as a child process with an
allowlisted environment. The installed layout is a symlinked
scripts directory under a private HOME, so one case runs the
command through that link.

Usage:
  ./run-tests.py configs/ai-docs/agents-cli/scripts/tests/read-coverage-taxonomy.test.py
"""

import os
import shutil
import subprocess
from pathlib import Path

from child_process_env import with_coverage_collector_variables

AGENTS_CLI = Path(__file__).resolve().parents[2]
COMMAND = AGENTS_CLI / "scripts" / "read-coverage-taxonomy"
TAXONOMY = AGENTS_CLI / "tools" / "test-coverage" / "coverage-taxonomy.md"


def run_command(command, *args, home):
    env = with_coverage_collector_variables({"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "LC_ALL": "C.UTF-8"})
    return subprocess.run([str(command), *args], capture_output=True, env=env, check=False)


def test_prints_the_test_standards_coverage_taxonomy_byte_for_byte(tmp_path):
    completed = run_command(COMMAND, home=tmp_path)
    assert (completed.returncode, completed.stdout, completed.stderr) == (0, TAXONOMY.read_bytes(), b"")


def test_resolves_the_taxonomy_when_run_through_the_installed_scripts_link(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "scripts").symlink_to(AGENTS_CLI / "scripts")
    completed = run_command(tmp_path / ".claude" / "scripts" / "read-coverage-taxonomy", home=tmp_path)
    assert (completed.returncode, completed.stdout) == (0, TAXONOMY.read_bytes())


def test_prints_its_usage_on_help_without_the_taxonomy(tmp_path):
    completed = run_command(COMMAND, "--help", home=tmp_path)
    first_line = completed.stdout.decode().partition("\n")[0]
    assert (completed.returncode, first_line) == (0, "read-coverage-taxonomy - print the test-standards coverage taxonomy")


def test_rejects_any_other_argument_with_its_usage_line(tmp_path):
    completed = run_command(COMMAND, "extra", home=tmp_path)
    assert (completed.returncode, completed.stdout, completed.stderr) == (2, b"", b"usage: read-coverage-taxonomy\n")


def test_fails_when_the_taxonomy_file_is_missing_from_its_tools_directory(tmp_path):
    scripts = tmp_path / "agents-cli" / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy2(COMMAND, scripts)
    completed = run_command(scripts / "read-coverage-taxonomy", home=tmp_path)
    expected_path = tmp_path / "agents-cli" / "tools" / "test-coverage" / "coverage-taxonomy.md"
    assert (completed.returncode, completed.stdout) == (1, b"")
    assert completed.stderr.decode().startswith(f"error: cannot read coverage taxonomy: {expected_path.resolve()}")
