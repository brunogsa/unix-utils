import importlib
import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli_bytes = importlib.import_module("python_cli").run_python_cli_bytes
SCRIPT = Path(__file__).resolve().parents[1] / "extract-public-document.py"
PUBLIC_CONTENT = (
    b"# Plan\n\n## Task Design\nPublic scope\n\n"
    b"```mermaid\ngraph LR\nClient --> Server\n```\n\n"
)


def export_document(tmp_path, *, content):
    document = tmp_path / "plan.md"
    document.write_bytes(content)
    return run_python_cli_bytes(SCRIPT, document)


@pytest.mark.parametrize("appendix", [
    b"Interview brief", b"Original solution brief", b"Original problem brief",
])
def test_exports_public_content_and_omits_the_entire_interview_appendix(tmp_path, appendix):
    result = export_document(
        tmp_path,
        content=PUBLIC_CONTENT + b"## " + appendix + b"\nPrivate decision\n"
        b"### Interview notes\n## Task Design\nPrivate task design\n"
        b"```mermaid\ngraph LR\nPrivate --> Decision\n```\n",
    )

    assert (result.returncode, result.stdout, result.stderr) == (0, PUBLIC_CONTENT, b"")


def test_exports_an_ordinary_document_unchanged(tmp_path):
    result = export_document(tmp_path, content=PUBLIC_CONTENT)

    assert (result.returncode, result.stdout, result.stderr) == (0, PUBLIC_CONTENT, b"")


@pytest.mark.parametrize("heading", [
    b" ## Interview brief", b"## Original solution brief ##",
    b"# Interview brief for Private topic", b"### ORIGINAL PROBLEM BRIEF",
    b"##Interview brief", b"##  Interview  brief", b"# Interview brief",
])
def test_rejects_malformed_or_exposed_interviews_without_partial_output(tmp_path, heading):
    result = export_document(tmp_path, content=PUBLIC_CONTENT + heading + b"\nPrivate reply\n")

    assert (result.returncode, result.stdout) == (1, b"")
    assert b"interview" in result.stderr
    assert b"Private" not in result.stderr


def test_preserves_public_mentions_of_the_interview_brief(tmp_path):
    public_content = PUBLIC_CONTENT + b"## Interview brief template\nUse the interview brief.\n"
    result = export_document(tmp_path, content=public_content)

    assert (result.returncode, result.stdout, result.stderr) == (0, public_content, b"")


def test_stops_at_a_reserved_line_inside_a_fence_on_stdin():
    public_content = "## Scope\r\n```markdown\r\n"
    document = public_content + "## Interview brief \t\r\nPrivate decision\r\n```\r\n"

    result = run_python_cli_bytes(SCRIPT, stdin=document)

    assert (result.returncode, result.stdout, result.stderr) == (0, public_content.encode(), b"")


def test_reports_a_missing_file_without_exporting_any_content(tmp_path):
    result = run_python_cli_bytes(SCRIPT, "missing.md", cwd=tmp_path)

    assert (result.returncode, result.stdout) == (1, b"")
    assert b"missing.md" in result.stderr


def test_rejects_multiple_files_before_reading_them():
    result = run_python_cli_bytes(SCRIPT, "plan.md", "spec.md")

    assert (result.returncode, result.stdout) == (1, b"")
    assert b"one document" in result.stderr


def test_help_lists_reserved_headings():
    result = run_python_cli_bytes(SCRIPT, "--help")

    assert (result.returncode, result.stderr) == (0, b"")
    assert b"## Interview brief" in result.stdout
    assert b"## Original problem brief" in result.stdout
    assert b"## Original solution brief" in result.stdout
