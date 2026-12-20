import subprocess
from pathlib import Path

import pytest


COMMAND = Path(__file__).resolve().parents[3] / "scripts" / "check-doc-format.py"

RULES_USAGE = "<density|hard-wrap|bullet-gap|bullet-structure|comments|rule-citations> [options] <files...>\n"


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


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_prints_its_usage_and_each_rule_to_stdout_on_request(flag):
    result = subprocess.run([COMMAND, flag], capture_output=True, text=True)

    assert (result.returncode, result.stderr) == (0, "")
    assert f"check-doc-format.py {RULES_USAGE}" in result.stdout
    assert "rule-citations" in result.stdout


@pytest.mark.parametrize("arguments", [[], ["spelling"], ["--fix"]])
def test_rejects_a_missing_or_unknown_rule_with_the_usage_line(arguments):
    result = subprocess.run([COMMAND, *arguments], capture_output=True, text=True)

    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr.startswith("usage: check-doc-format.py ")
    assert result.stderr.endswith(f" {RULES_USAGE}")


def test_names_the_read_only_rule_when_it_refuses_a_repair(tmp_path):
    document = tmp_path / "notes.md"
    document.write_text("# Notes\n")

    refused = subprocess.run([COMMAND, "density", "--fix", document], capture_output=True, text=True)

    assert (refused.returncode, refused.stdout) == (2, "")
    assert refused.stderr.endswith("accepts read-only checks\n")
    assert refused.stderr.startswith("check-doc-format.py ")


def test_forwards_the_checker_output_and_exit_status(tmp_path):
    document = tmp_path / "wall.md"
    document.write_text("word " * 120 + "\n")

    result = subprocess.run([COMMAND, "density", document], capture_output=True, text=True)

    assert result.returncode == 1
    assert result.stdout == f"== {document}\n1:600:120\n"


def test_runs_the_checker_through_a_scripts_link_with_no_tools_link(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    (install / "scripts").symlink_to(COMMAND.parent)
    document = tmp_path / "wall.md"
    document.write_text("word " * 120 + "\n")

    result = subprocess.run(
        [install / "scripts" / COMMAND.name, "density", document], capture_output=True, text=True,
    )

    assert (result.returncode, result.stdout) == (1, f"== {document}\n1:600:120\n")
