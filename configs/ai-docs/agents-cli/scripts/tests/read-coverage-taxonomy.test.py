import os
import shutil
import subprocess
from pathlib import Path

import pytest

AGENTS_CLI = Path(__file__).resolve().parents[2]
COMMAND = AGENTS_CLI / "scripts" / "read-coverage-taxonomy.py"
TAXONOMY = AGENTS_CLI / "tools" / "test-coverage" / "coverage-taxonomy.md"


@pytest.fixture
def run_command(tmp_path, child_process_env):
    env = child_process_env({
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path), "LC_ALL": "C.UTF-8",
    })

    def run(command, *args):
        return subprocess.run([str(command), *args], capture_output=True, env=env, check=False)

    return run


def test_prints_the_test_standards_coverage_taxonomy_byte_for_byte(run_command):
    completed = run_command(COMMAND)
    assert (completed.returncode, completed.stdout, completed.stderr) == (0, TAXONOMY.read_bytes(), b"")


def test_resolves_the_taxonomy_when_run_through_the_installed_scripts_link(tmp_path, run_command):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "scripts").symlink_to(AGENTS_CLI / "scripts")
    completed = run_command(tmp_path / ".claude" / "scripts" / "read-coverage-taxonomy.py")
    assert (completed.returncode, completed.stdout) == (0, TAXONOMY.read_bytes())


def test_prints_its_usage_on_help_without_the_taxonomy(run_command):
    completed = run_command(COMMAND, "--help")
    first_line = completed.stdout.decode().partition("\n")[0]
    assert (completed.returncode, first_line) == (0, "read-coverage-taxonomy.py - print the test-standards coverage taxonomy")


def test_rejects_any_other_argument_with_its_usage_line(run_command):
    completed = run_command(COMMAND, "extra")
    assert (completed.returncode, completed.stdout, completed.stderr) == (2, b"", b"usage: read-coverage-taxonomy.py\n")


def test_fails_when_the_taxonomy_file_is_missing_from_its_tools_directory(tmp_path, run_command):
    scripts = tmp_path / "agents-cli" / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy2(COMMAND, scripts)
    completed = run_command(scripts / "read-coverage-taxonomy.py")
    expected_path = tmp_path / "agents-cli" / "tools" / "test-coverage" / "coverage-taxonomy.md"
    assert (completed.returncode, completed.stdout) == (1, b"")
    assert completed.stderr.decode().startswith(f"error: cannot read coverage taxonomy: {expected_path.resolve()}")
