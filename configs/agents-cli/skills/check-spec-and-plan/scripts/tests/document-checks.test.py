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


@pytest.mark.parametrize(
    ("status", "diagnostic"),
    [(2, "error: plan.md could not be read"), (1, None)],
    ids=["prints-its-own-diagnostic", "diagnostic-already-printed"],
)
def test_check_error_carries_the_exit_status_and_optional_diagnostic(document_checks, status, diagnostic):
    error = document_checks.CheckError(status, diagnostic)

    assert error.status == status
    assert error.message == diagnostic
    if diagnostic is not None:
        assert str(error) == diagnostic


def test_writes_the_original_diagnostic_bytes_with_line_breaks(document_checks, capsysbinary):
    diagnostic = "Échec de validation".encode("utf-8")
    document_checks.write_stderr_lines([diagnostic.decode("latin-1"), "Try again"])

    captured = capsysbinary.readouterr()
    assert captured.err == diagnostic + b"\nTry again\n"


def unexpected_check(*args):
    pytest.fail(f"Unexpected document check for {args!r}")


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--help"], (0, "Document help\n", "")),
        ([], (2, "", "Usage: check-document.py <doc>\n")),
        (["--help", "plan.md"], (2, "", "Usage: check-document.py <doc>\n")),
    ],
    ids=["help", "no-argument", "help-with-extra-argument"],
)
def test_handles_help_and_invalid_arguments_before_loading_a_document(document_checks, capsys, args, expected):
    result = document_checks.run_document_check(
        args, usage="Usage: check-document.py <doc>",
        print_help=lambda: print("Document help"), check=unexpected_check,
    )

    stdout, stderr = capsys.readouterr()
    assert (result, stdout, stderr) == expected


@pytest.mark.parametrize(
    ("content", "diagnostic"),
    [
        (None, "error: cannot read "),
        (b"\xff", "error: cannot read "),
        (b"# Notes: Merged offers\n", "opens with neither '# Plan' nor '# Spec'"),
    ],
    ids=["missing", "invalid-utf8", "unrecognized-heading"],
)
def test_reports_document_input_errors_before_running_the_check(
    document_checks, capsys, tmp_path, content, diagnostic
):
    path = tmp_path / "merged-offers.md"
    if content is not None:
        path.write_bytes(content)

    status = document_checks.run_document_check(
        [str(path)], usage="Usage: check-document.py <doc>",
        print_help=unexpected_check, check=unexpected_check,
    )

    assert status == 2
    stdout, stderr = capsys.readouterr()
    assert not stdout
    assert str(path) in stderr
    assert diagnostic in stderr


def test_passes_utf8_document_text_to_the_check_when_the_default_encoding_is_ascii(
    document_checks, tmp_path, use_ascii_default_for_document
):
    path = tmp_path / "merged-offers.md"
    text = "---\nstatus: draft\n---\n\n# Plan: Conceder bolsas de educação\n"
    path.write_text(text, encoding="utf-8")
    use_ascii_default_for_document(path)

    def check(document_path, document_text, kind):
        assert (document_path, document_text, kind) == (str(path), text, "Plan")
        return 1

    status = document_checks.run_document_check(
        [str(path)], usage="Usage: check-document.py <doc>",
        print_help=unexpected_check, check=check,
    )

    assert status == 1
