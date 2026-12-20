import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables


SCRIPT = Path(__file__).resolve().parent.parent / "check-pr-body-size.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
USAGE = "check-pr-body-size.py <file> [warn-margin]"


def _run(*args):
    result = run_python_cli(SCRIPT, *args)
    return result.returncode, result.stdout, result.stderr


def _run_process(*args):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        capture_output=True,
        encoding="utf-8",
        env=with_coverage_collector_variables({"LC_ALL": "C", "PYTHONUTF8": "0"}),
    )
    return result.returncode, result.stdout, result.stderr


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_should_print_help_to_stdout(flag):
    status, stdout, stderr = _run(flag)

    assert status == 0
    assert USAGE in stdout
    assert "extract-md-sections.py" in stdout
    assert stderr == ""


@pytest.mark.parametrize("args", [(), ("",)])
def test_should_print_the_missing_file_argument_error_and_help_to_stderr(args):
    status, stdout, stderr = _run(*args)

    assert status == 1
    assert stdout == ""
    assert stderr.startswith("error: missing <file> argument\n")
    assert USAGE in stderr


def test_should_report_a_missing_file_path_on_stderr(tmp_path):
    path = tmp_path / "missing body.md"

    assert _run(path) == (1, "", f"error: file not found: {path}\n")


@pytest.mark.parametrize("suffix", ["/", "/."])
def test_should_report_the_exact_operand_when_a_regular_file_has_a_directory_suffix(tmp_path, suffix):
    path = tmp_path / "body.md"
    path.write_bytes(b"Body\n")
    operand = f"{path}{suffix}"

    assert _run(operand) == (1, "", f"error: file not found: {operand}\n")


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read a file whose permission bits deny reads")
def test_should_report_the_path_and_reason_when_read_permission_is_denied(tmp_path):
    path = tmp_path / "unreadable body.md"
    path.write_bytes(b"Body\n")
    path.chmod(0)

    assert _run_process(path) == (1, "", f"error: cannot read file: {path}: Permission denied\n")


@pytest.mark.parametrize(
    "size, margin_args, status, message",
    [
        (62036, (), 0, "OK: 62036 chars (62036 bytes) - under the 65536 cap (3500 to spare)."),
        (62037, (), 2, "CLOSE: 62037 chars (62037 bytes) - within 3500 of the 65536 cap. Consider trimming."),
        (62037, ("",), 2, "CLOSE: 62037 chars (62037 bytes) - within 3500 of the 65536 cap. Consider trimming."),
        (65536, (), 2, "CLOSE: 65536 chars (65536 bytes) - within 3500 of the 65536 cap. Consider trimming."),
        (65537, (), 3, "OVER LIMIT: 65537 chars (65537 bytes) - GitHub caps bodies at 65536. Trim 1 chars."),
        (65528, ("+08",), 0, "OK: 65528 chars (65528 bytes) - under the 65536 cap (8 to spare)."),
        (65529, ("+08",), 2, "CLOSE: 65529 chars (65529 bytes) - within 8 of the 65536 cap. Consider trimming."),
        (65536, ("-4",), 0, "OK: 65536 chars (65536 bytes) - under the 65536 cap (0 to spare)."),
        (65537, ("-4",), 3, "OVER LIMIT: 65537 chars (65537 bytes) - GitHub caps bodies at 65536. Trim 1 chars."),
    ],
)
def test_should_use_strict_thresholds_and_report_the_exact_verdict(tmp_path, size, margin_args, status, message):
    path = tmp_path / "body.md"
    path.write_bytes(b"x" * size)

    assert _run(path, *margin_args) == (status, message + "\n", "")


def test_should_count_utf8_characters_and_raw_bytes_under_the_c_locale(tmp_path):
    path = tmp_path / "body with spaces.md"
    path.write_bytes("café \U0001f642\r\n".encode("utf-8"))

    assert _run_process(path) == (0, "OK: 8 chars (12 bytes) - under the 65536 cap (65528 to spare).\n", "")


def test_should_reject_a_nondecimal_warning_margin(tmp_path):
    path = tmp_path / "body.md"
    path.write_bytes(b"Body\n")

    assert _run(path, "eight") == (1, "", "error: warn-margin must be a decimal integer: 'eight'\n")


def test_should_report_invalid_utf8_as_unreadable(tmp_path):
    path = tmp_path / "invalid utf8.md"
    path.write_bytes(b"\xff\n")

    assert _run_process(path) == (1, "", f"error: file is not valid UTF-8: {path}\n")
