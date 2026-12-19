import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def density_fixer():
    source = Path(__file__).resolve().parents[1] / "fix-density.py"
    spec = importlib.util.spec_from_file_location("fix-density", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_applies_distinct_caps_to_prose_and_bullets(density_fixer, tmp_path):
    first = "Alpha keeps five separate words."
    second = "Beta has two."
    line = f"{first} {second}"
    document = tmp_path / "caps.md"
    document.write_text(f"{line}\n\n- {line}\n", encoding="utf-8")

    exit_code = density_fixer.main([
        "--max-chars", "80", "--max-words", "20",
        "--bullet-chars", "40", "--bullet-words", "10",
        "--", str(document),
    ])

    assert exit_code == 0
    assert document.read_text(encoding="utf-8") == f"{line}\n\n- {first}\n  - {second}\n"


def test_applies_bullet_word_and_character_limits_to_gap_repairs(density_fixer, tmp_path):
    document = tmp_path / "notes.md"
    document.write_text("- Send the update.\n- Ask for a copy.\n- Done.\n", encoding="utf-8")

    assert density_fixer.main(["--bullet-chars", "40", "--bullet-words", "6", str(document)]) == 0
    assert document.read_text(encoding="utf-8") == "- Send the update.\n- Ask for a copy.\n\n- Done.\n"


def test_splits_only_new_lines_and_keeps_a_preexisting_violation(density_fixer, fixer, monkeypatch):
    checkout = fixer.new_repo("doc-density")
    original = "Old wording still exceeds the limit\n"
    document = fixer.write("notes.md", original, directory=checkout)
    fixer.commit_all(checkout)
    document.write_text(f"{original}\nFresh short line. Another new line.\n", encoding="utf-8")
    monkeypatch.chdir(checkout)

    assert density_fixer.main(["--changed-only", "--max-chars", "25", document.name]) == 0
    assert document.read_text(encoding="utf-8") == f"{original}\nFresh short line.\n\nAnother new line.\n"


def test_keeps_both_halves_within_the_caps_even_when_the_split_is_less_balanced(density_fixer):
    line = "Consider reinitialization. Retry once. Verify the encoding."

    assert density_fixer.split_line(line, 38, 4) == [
        "Consider reinitialization. Retry once.", "", "Verify the encoding.",
    ]
    assert density_fixer.split_line(line, 38, 5) == [
        "Consider reinitialization.", "", "Retry once. Verify the encoding.",
    ]


def test_chooses_the_most_balanced_split_when_both_options_fit(density_fixer):
    line = "Alpha sentence ends. Beta is brief. Gamma follows with detail."

    assert density_fixer.split_line(line, 45, 10) == [
        "Alpha sentence ends. Beta is brief.", "", "Gamma follows with detail.",
    ]


@pytest.mark.parametrize(("prefix", "expected"), [
    ("", "I am in a lab. Go to it.\n\nInternationalize. OK.\n"),
    ("- ", "- I am in a lab.\n  - Go to it. Internationalize. OK.\n"),
])
def test_uses_the_line_specific_caps_to_choose_the_split(density_fixer, tmp_path, prefix, expected):
    document = tmp_path / "caps.md"
    document.write_text(f"{prefix}I am in a lab. Go to it. Internationalize. OK.\n")
    caps = density_fixer.DensityCaps(prose=(25, 20), bullet=(80, 7))

    assert density_fixer.split_pass(document, caps, changed_only=False) == []
    assert document.read_text() == expected


def test_does_not_split_at_the_period_in_an_ordered_list_marker(density_fixer):
    assert density_fixer.split_line("1. An ordered step without a sentence boundary", 20, 20) is None


def test_checks_changed_line_scope_before_attempting_repairs(density_fixer, tmp_path, monkeypatch, capsys):
    path = tmp_path / "notes.md"
    original = "Notes with no Git history.\n"
    path.write_text(original, encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert density_fixer.main(["--changed-only", path.name]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "check-density.py" in output.err
    assert path.read_text(encoding="utf-8") == original


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            [],
            "usage: fix-density.py [--max-chars N] [--max-words N] [--bullet-chars N] "
            "[--bullet-words N] [--changed-only] <file>...",
        ),
        (["--unknown"], "fix-density.py: unknown opt: --unknown"),
    ],
)
def test_reports_invalid_invocations_on_stderr(density_fixer, arguments, message, capsys):
    assert density_fixer.main(arguments) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == f"{message}\n"
