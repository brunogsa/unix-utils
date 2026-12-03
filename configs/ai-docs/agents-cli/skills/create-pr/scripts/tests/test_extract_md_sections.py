import errno
import runpy
import subprocess
import sys
from pathlib import Path

import pytest


EXTRACTOR = Path(__file__).resolve().parents[1] / "extract-md-sections.py"
TITLE = b"Revis\xc3\xa3o"
SECTION = b"## " + TITLE + b"\nline\n"


def extract(directory, *args, utf8_mode="1", stdio_encoding="utf-8"):
    env = {
        "LC_ALL": "C",
        "PYTHONCOERCECLOCALE": "0",
        "PYTHONUTF8": utf8_mode,
        "PYTHONIOENCODING": stdio_encoding,
    }
    command = [sys.executable, str(EXTRACTOR)]
    if sys.platform == "darwin" and utf8_mode == "0":
        command = [
            sys.executable,
            "-c",
            "import os, runpy, sys\n"
            "sys.argv = [sys.argv[1], *(os.fsencode(arg).decode("
            "'ascii', 'surrogateescape') for arg in sys.argv[2:])]\n"
            "runpy.run_path(sys.argv[0], run_name='__main__')\n",
            str(EXTRACTOR),
        ]
    return subprocess.run(command + list(args), cwd=directory, env=env, capture_output=True)


@pytest.mark.parametrize("suffix", [b"/", b"/."])
def test_rejects_a_directory_suffix_on_a_regular_file(tmp_path, suffix):
    (tmp_path / "fixture.md").write_bytes(SECTION)
    operand = b"fixture.md" + suffix

    result = extract(tmp_path, operand, TITLE)

    assert (result.returncode, result.stdout, result.stderr) == (
        1, b"", b"error: file not found: " + operand + b"\n"
    )


def test_reports_permission_denied_for_an_existing_document(tmp_path, monkeypatch, capsysbinary):
    (tmp_path / "draft.md").write_bytes(SECTION)
    original_open = open

    def deny_document_open(filename, *args, **kwargs):
        if filename == "draft.md":
            raise PermissionError(errno.EACCES, "Permission denied", filename)
        return original_open(filename, *args, **kwargs)

    with monkeypatch.context() as cli, pytest.raises(SystemExit) as exit_status:
        cli.chdir(tmp_path)
        cli.setattr(sys, "argv", [str(EXTRACTOR), "draft.md", "Context"])
        cli.setattr("builtins.open", deny_document_open)
        runpy.run_path(str(EXTRACTOR), run_name="__main__")

    stdout, stderr = capsysbinary.readouterr()
    assert (exit_status.value.code, stdout, stderr) == (
        1, b"", b"error: cannot read draft.md: Permission denied\n"
    )


@pytest.mark.parametrize(
    ("document", "title", "expected"),
    [
        pytest.param(b"## Topic\nlast", b"Topic", b"## Topic\nlast\n", id="missing-final-lf"),
        pytest.param(b"## Topic\nlast\n\n\n", b"Topic", b"## Topic\nlast\n", id="trailing-lf"),
        pytest.param(
            b"## Topic\r\nfirst\rsecond\r\n",
            b"Topic\r",
            b"## Topic\r\nfirst\rsecond\r\n",
            id="carriage-returns",
        ),
    ],
)
def test_preserves_lf_record_boundaries(tmp_path, document, title, expected):
    (tmp_path / "fixture.md").write_bytes(document)

    result = extract(tmp_path, b"fixture.md", title)

    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b"")


def test_returns_a_zero_match_for_an_empty_document(tmp_path):
    (tmp_path / "empty.md").write_bytes(b"")

    result = extract(tmp_path, b"empty.md", b"Topic")

    assert result.returncode == 2
    assert result.stdout == b""


@pytest.mark.parametrize("utf8_mode", ["1", "0"], ids=["UTF-8 argv", "ASCII argv"])
def test_matches_utf8_title_bytes_in_either_argument_mode(tmp_path, utf8_mode):
    (tmp_path / "fixture.md").write_bytes(SECTION)

    result = extract(tmp_path, b"fixture.md", TITLE, utf8_mode=utf8_mode)

    assert (result.returncode, result.stdout, result.stderr) == (0, SECTION, b"")


@pytest.mark.parametrize("stdio_encoding", ["utf-8", "ascii"])
def test_preserves_filename_and_missing_title_bytes_in_diagnostics(tmp_path, stdio_encoding):
    filename = TITLE + b".md"
    (tmp_path / filename.decode("utf-8")).write_bytes(SECTION)

    result = extract(tmp_path, filename, TITLE + b"?", stdio_encoding=stdio_encoding)

    assert (result.returncode, result.stdout, result.stderr) == (
        2,
        b"",
        b"warning: section not found: '## " + TITLE + b"?'\n"
        b"warning: no requested section matched in " + filename + b"\n"
        b"hint: list sections with  grep -n '^## ' \"" + filename + b"\"\n",
    )


def test_displays_a_leading_hyphen_filename_as_a_relative_path_in_the_zero_match_hint(tmp_path):
    (tmp_path / "-fixture.md").write_bytes(SECTION)

    result = extract(tmp_path, b"-fixture.md", b"Missing")

    assert (result.returncode, result.stdout, result.stderr) == (
        2,
        b"",
        b"warning: section not found: '## Missing'\n"
        b"warning: no requested section matched in -fixture.md\n"
        b"hint: list sections with  grep -n '^## ' \"./-fixture.md\"\n",
    )
