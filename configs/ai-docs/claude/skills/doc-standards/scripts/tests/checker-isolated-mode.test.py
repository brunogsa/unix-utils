"""Every Python checker runs under `python3 -I`.

Isolated mode leaves the script's own directory off sys.path,
so a checker that imports a sibling by module name exits 2
there instead of checking the file. Hooks run Python with -I,
so that exit 2 silently turns every check into "no signal".

Checkers are discovered by glob, like the failure-contract
suite, so a new checker is held to this the moment it lands.
"""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent

PYTHON_CHECKERS = [
    pytest.param(checker, id=checker.name)
    for checker in sorted(SCRIPTS_DIR.glob("check-*.py"))
    + sorted(SCRIPTS_DIR.glob("fix-*.py"))
]

CLEAN_MARKDOWN = (
    "# Release notes\n"
    "\n"
    "The nightly export now keeps thirty days of history.\n"
    "\n"
    "- Rollback steps live beside the migration.\n"
)


@pytest.mark.parametrize("checker", PYTHON_CHECKERS)
def test_checker_passes_a_clean_markdown_file_under_isolated_mode(checker, tmp_path):
    clean_file = tmp_path / "release-notes.md"
    clean_file.write_text(CLEAN_MARKDOWN, encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-I", str(checker), str(clean_file)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
