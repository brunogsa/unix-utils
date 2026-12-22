import importlib.util
import io
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "check-document-links.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT
COMMIT = "9a487dfe62bacc27ba3f2d7faf45c3c9f0649982"
BLOB = "https://github.com/example/ledger/blob"


@pytest.fixture
def check(checker_from_spec):
    spec = importlib.util.spec_from_file_location("check-document-links", SCRIPT)
    return checker_from_spec(spec, cli_path=CLI_SCRIPT)


def test_portable_sources_and_appendix_references_pass_together(tmp_path):
    document = tmp_path / "spec.md"
    document.write_text(
        "[Decisions](#appendix) and [proof][ledger].\n\n"
        "[Guide](http://example.org/guide) and <https://example.org/paper>.\n\n"
        "[Project](https://github.com/example/ledger) and [issue](https://github.com/example/ledger/issues/24).\n\n"
        f"[ledger]: {BLOB}/{COMMIT}/src/report.py#L1-L18\n\n"
        "# Appendix\n\n"
        f"[Single line]({BLOB}/{COMMIT}/tests/report.py#L4-L4)\n"
    )

    result = subprocess.run([str(CLI_SCRIPT), str(document)], capture_output=True, text=True, timeout=15)

    assert result.returncode == 0
    assert result.stdout == ""


@pytest.mark.parametrize(
    "target",
    [
        "notes.md",
        "../checkout/plan.md#tasks",
        "/private/tmp/session/brief.md",
        "~/scratchpad/evidence.txt",
        "file:///tmp/proof.md",
        "http://localhost:8000/spec",
        "https://127.0.0.1/report",
        "http://[::1]:4000/results",
        "https://192.168.0.1/guide",
        "https://example.org:0/readme",
        "https://example.org:65536/readme",
        "https://api.github.com/repos/example/ledger/contents/src/report.py",
        f"https://api.github.com/repos/example/ledger/git/blobs/{COMMIT}",
        "https://github.com/example/ledger/tree/main/src",
        "https://github.com/example/ledger/blame/main/src/report.py#L12-L14",
        "https://github.com/example/ledger/raw/main/src/report.py",
        f"{BLOB}/main/src/report.py#L1-L4",
        f"{BLOB}/v1.1/src/report.py#L1-L4",
        f"{BLOB}/{COMMIT[:-1]}/src/report.py#L1-L4",
        f"{BLOB}/{COMMIT}a/src/report.py#L1-L4",
        f"{BLOB}/{'z' * 40}/src/report.py#L1-L4",
        f"{BLOB}/{COMMIT}/src/report.py",
        f"{BLOB}/{COMMIT}/src/report.py#L1",
        f"{BLOB}/{COMMIT}/src/report.py#L0-L4",
        f"{BLOB}/{COMMIT}/src/report.py#L9-L8",
        f"https://raw.githubusercontent.com/example/ledger/{COMMIT}/src/report.py",
    ],
)
def test_private_or_unpinned_sources_block_the_document(tmp_path, check, target):
    document = tmp_path / "plan.md"
    document.write_text(f"# Plan\n\n[Evidence]({target})\n")

    result = check(document)

    assert result.returncode == 1
    assert "plan.md:3" in result.stdout


@pytest.mark.parametrize(
    "body",
    [
        "[Result][proof]\n\n[proof]: /tmp/report.md",
        "![Chart](chart.png)",
        "<http://localhost:8080/log>",
        "Source: https://github.com/example/ledger/blob/main/src/report.py",
        "| Evidence |\n| --- |\n| [Draft](session/notes.md) |",
        "<details>\n<summary>Proof</summary>\n\n[Log](logs/run.txt)\n\n</details>",
        '<details><summary>Proof</summary><a href="/tmp/run.log">Log</a></details>',
        '<img alt="Plot" src="fixtures/plot.png">',
        '<img src="https://example.org/diagram.svg" srcset="../diagram.svg 2x">',
        '<picture><source srcset="https://example.org/plot.svg 1x, ../diagram.svg 2x"></picture>',
    ],
)
def test_a_local_source_still_blocks_the_document_in_other_link_forms(tmp_path, check, body):
    document = tmp_path / "spec.md"
    document.write_text(body)

    result = check(document)

    assert result.returncode == 1
    assert "spec.md:" in result.stdout


def test_credentials_block_the_link_without_exposing_them_in_diagnostics(tmp_path, check):
    document = tmp_path / "spec.md"
    document.write_text("[Guide](https://reader:private-pass@example.org/guide)")
    result = check(document)
    assert result.returncode == 1
    assert "spec.md:1" in result.stdout
    assert "private-pass" not in result.stdout + result.stderr


def test_rejected_local_url_does_not_expose_a_query_token_in_diagnostics(tmp_path, check):
    document = tmp_path / "plan.md"
    document.write_text("[Guide](https://localhost:8443/guide?access_token=secret)")
    result = check(document)
    assert result.returncode == 1
    assert "plan.md:1" in result.stdout
    assert "secret" not in result.stdout + result.stderr


def test_public_image_alternatives_are_allowed(tmp_path, check):
    document = tmp_path / "spec.md"
    document.write_text(
        '<picture><source srcset="https://example.org/small.svg 1x, https://example.org/large.svg 2x">'
        '<img src="https://example.org/small.svg" srcset="https://example.org/large.svg 2x"></picture>'
    )
    assert check(document).returncode == 0


def test_link_examples_and_file_names_in_code_are_inert(tmp_path, check):
    document = tmp_path / "plan.md"
    document.write_text(
        "Change `src/index.py`. Avoid `[draft](draft.md)`.\n\n"
        "```md\n[proof](/tmp/proof.md)\n<img src='chart.svg'>\n```\n"
    )
    assert check(document).returncode == 0


def test_stdin_reports_each_local_source_alongside_valid_links(check, monkeypatch):
    text = "[Draft](draft.md)\n\n[Public](https://example.org)\n\n[Notes](notes.md)"
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))

    result = check("-")

    assert result.returncode == 1
    assert "draft.md" in result.stdout
    assert "notes.md" in result.stdout
    assert "example.org" not in result.stdout


@pytest.mark.parametrize("args", [(), ("--bogus",), ("plan.md", "spec.md")])
def test_invalid_invocation_reports_a_usage_error(check, args):
    result = check(*args)
    assert result.returncode == 2
    assert result.stderr


def test_missing_input_names_the_document_and_fails_as_a_read_error(tmp_path, check):
    result = check(tmp_path / "missing.md")
    assert result.returncode == 2
    assert "missing.md" in result.stderr


def test_invalid_utf8_blocks_the_check_instead_of_skipping_unreadable_text(tmp_path, check):
    document = tmp_path / "plan.md"
    document.write_bytes(b"\xff[Log](run.log)")
    result = check(document)
    assert result.returncode == 2
    assert result.stderr


def test_help_describes_usage_without_requiring_a_document(check):
    result = check("--help")
    assert result.returncode == 0
    assert "check-document-links.py" in result.stdout
    assert result.stderr == ""
