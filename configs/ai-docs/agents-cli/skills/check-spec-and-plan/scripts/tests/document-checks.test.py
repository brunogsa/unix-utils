import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def document_checks():
    path = Path(__file__).resolve().parents[1] / "document_checks.py"
    spec = importlib.util.spec_from_file_location("document_checks", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("document", "heading"),
    [
        ("\n# Plan: Merged offers\n\n---\n", "# Plan: Merged offers"),
        ("\n---\nstatus: draft\n---\n\n# Spec: Merged offers\n", "# Spec: Merged offers"),
        ("---\nstatus: draft\n---\n# Spec: Merged offers\n", "# Spec: Merged offers"),
        ("---\nstatus: draft\n# Spec: Merged offers\n", "---"),
        ("---\nstatus: draft\n---\n \n", ""),
        ("\n\n", ""),
    ],
    ids=[
        "without-frontmatter", "blank-after-frontmatter", "heading-after-frontmatter",
        "open-frontmatter", "frontmatter-only", "blank",
    ],
)
def test_reads_the_first_heading_after_optional_frontmatter(document_checks, document, heading):
    assert document_checks.read_first_heading_line(document) == heading


def test_formats_each_diagnostic_as_an_indented_bullet(document_checks):
    assert document_checks.bulleted(["T2: Merged offers", "T3: Update stock"]) == [
        "  - T2: Merged offers",
        "  - T3: Update stock",
    ]


def test_writes_the_original_diagnostic_bytes_with_line_breaks(document_checks, capsysbinary):
    diagnostic = "Échec de validation".encode("utf-8")
    document_checks.write_stderr_lines([diagnostic.decode("latin-1"), "Try again"])

    captured = capsysbinary.readouterr()
    assert captured.err == diagnostic + b"\nTry again\n"
