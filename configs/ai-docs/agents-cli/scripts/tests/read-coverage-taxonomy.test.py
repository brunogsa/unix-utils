import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
AGENTS_CLI = CHECKOUT_SCRIPTS.parent
COMMAND = AGENTS_CLI / "scripts" / "read-coverage-taxonomy.py"
TAXONOMY = AGENTS_CLI / "tools" / "test-coverage" / "coverage-taxonomy.md"


def load_taxonomy_reader(command=COMMAND):
    spec = importlib.util.spec_from_file_location("read-coverage-taxonomy", SCRIPTS / COMMAND.name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(command)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run_command(tmp_path, child_process_env):
    env = child_process_env({
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path), "LC_ALL": "C.UTF-8",
    })

    def run(command, *args):
        return subprocess.run([str(command), *args], capture_output=True, env=env, check=False)

    return run


def test_prints_the_test_standards_coverage_taxonomy_byte_for_byte(capsysbinary):
    status = load_taxonomy_reader().main([])

    captured = capsysbinary.readouterr()
    assert (status, captured.out, captured.err) == (0, TAXONOMY.read_bytes(), b"")


def test_resolves_the_taxonomy_when_run_through_the_installed_scripts_link(tmp_path, run_command):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "scripts").symlink_to(AGENTS_CLI / "scripts")
    completed = run_command(tmp_path / ".claude" / "scripts" / "read-coverage-taxonomy.py")
    assert (completed.returncode, completed.stdout) == (0, TAXONOMY.read_bytes())


def test_prints_its_usage_on_help_without_the_taxonomy(tmp_path, capsys):
    command = tmp_path / "scripts" / COMMAND.name
    status = load_taxonomy_reader(command).main(["--help"])

    output = capsys.readouterr().out
    first_line = output.partition("\n")[0]
    assert (status, first_line) == (0, "read-coverage-taxonomy.py - print the test-standards coverage taxonomy")
    assert output.rstrip().endswith("any argument other than --help was given.")


def test_rejects_any_other_argument_with_its_usage_line(capsys):
    status = load_taxonomy_reader().main(["extra"])

    captured = capsys.readouterr()
    assert (status, captured.out, captured.err) == (2, "", "usage: read-coverage-taxonomy.py\n")


def test_fails_when_the_taxonomy_file_is_missing_from_its_tools_directory(tmp_path, capsys):
    agents_cli = tmp_path / "agents-cli"
    command = agents_cli / "scripts" / COMMAND.name
    expected_path = agents_cli / "tools" / "test-coverage" / "coverage-taxonomy.md"

    status = load_taxonomy_reader(command).main([])

    captured = capsys.readouterr()
    assert (status, captured.out) == (1, "")
    assert captured.err.startswith(f"error: cannot read coverage taxonomy: {expected_path}")
