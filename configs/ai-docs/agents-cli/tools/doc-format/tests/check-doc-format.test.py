import subprocess
from pathlib import Path

import pytest


COMMAND = Path(__file__).resolve().parents[3] / "scripts" / "check-doc-format"


@pytest.mark.parametrize("rule", [
    "density", "hard-wrap", "bullet-gap", "bullet-structure", "rule-citations",
])
def test_accepts_a_clean_document_by_relative_path(tmp_path, rule):
    document = tmp_path / "release notes.md"
    document.write_text("# Notes\n\nShipped today.\n")
    result = subprocess.run(
        [COMMAND, rule, document.name], cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


def test_comments_supports_extension_discovery():
    result = subprocess.run([COMMAND, "comments", "--list-extensions"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "py" in result.stdout


def test_comments_displays_usage_on_request():
    result = subprocess.run(
        [COMMAND, "comments", "--help"], capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "--list-extensions" in result.stdout
    assert "--changed-only" in result.stdout
    assert result.stderr == ""


def test_preserves_violations_and_rejects_repairs(tmp_path):
    document = tmp_path / "notes.md"
    source = "- First.\n  - Detail.\n- Second.\n"
    document.write_text(source)
    finding = subprocess.run([COMMAND, "bullet-gap", document], capture_output=True, text=True)
    assert finding.returncode == 1
    assert document.name in finding.stdout

    refused = subprocess.run([COMMAND, "bullet-gap", "--fix", document], capture_output=True, text=True)
    assert refused.returncode == 2
    assert document.read_text() == source
