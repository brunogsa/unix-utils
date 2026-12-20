import importlib.util
import os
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
    "checker_source",
    [
        "#!/bin/sh\nprintf 'checker failed\\n' >&2\nexit 2\n",
        "#!/usr/bin/env python3\nimport sys\nif __name__ == '__main__':\n"
        "    print('checker failed', file=sys.stderr)\n    sys.exit(2)\n",
    ],
    ids=["shell-checker", "python-checker-without-main-function"],
)
def test_reports_alternate_density_checker_failure(density_fixer, tmp_path, monkeypatch, capsys, checker_source):
    checker = tmp_path / "check-density.py"
    checker.write_text(checker_source, encoding="utf-8")
    checker.chmod(0o755)
    monkeypatch.setattr(density_fixer, "DENSITY_SCRIPT", checker)
    document = tmp_path / "notes.md"
    original = "First sentence. Second sentence.\n"
    document.write_text(original, encoding="utf-8")

    assert density_fixer.main(["--max-chars", "20", str(document)]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == f"fix-density.py: check-density.py failed for {document}: checker failed\n"
    assert document.read_text(encoding="utf-8") == original


def test_accepts_a_checker_that_finishes_without_an_explicit_exit(density_fixer, tmp_path, monkeypatch, capsys):
    checker = tmp_path / "check-density.py"
    checker.write_text(
        "#!/usr/bin/env python3\nfrom pathlib import Path\nimport sys\n"
        "Path('checked').write_text(sys.argv[-1], encoding='utf-8')\n",
        encoding="utf-8",
    )
    checker.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(density_fixer, "DENSITY_SCRIPT", checker)
    document = tmp_path / "notes.md"
    document.write_text("Short line.\n", encoding="utf-8")

    assert density_fixer.main([str(document)]) == 0
    assert (tmp_path / "checked").read_text(encoding="utf-8") == str(document)
    assert capsys.readouterr() == ("", "")


def test_reports_checker_text_exit_with_isolated_environment(density_fixer, tmp_path, monkeypatch):
    variable = "UNIX_UTILS_TEST_DENSITY_CHECKER"
    monkeypatch.setenv(variable, "")
    monkeypatch.delenv(variable)
    checker = tmp_path / "alternate-checker.py"
    checker.write_text(
        "#!/usr/bin/env python3\nimport os\nimport sys\n"
        f"os.environ[{variable!r}] = 'checker value'\n"
        "sys.exit('checker failed')\n",
        encoding="utf-8",
    )
    checker.chmod(0o755)

    result = density_fixer.run_checker([str(checker)], script_index=0)

    assert result.returncode == 1
    assert result.stderr == "checker failed\n"
    assert result.stdout == ""
    assert variable not in os.environ


def test_reports_missing_density_checker(density_fixer, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(density_fixer, "DENSITY_SCRIPT", tmp_path / "check-density.py")
    document = tmp_path / "notes.md"
    original = "First sentence. Second sentence.\n"
    document.write_text(original, encoding="utf-8")

    assert density_fixer.main(["--max-chars", "20", str(document)]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith("fix-density.py: cannot read ")
    assert "No such file or directory" in output.err
    assert document.read_text(encoding="utf-8") == original


@pytest.mark.parametrize(
    ("checker_source", "expected"),
    [
        pytest.param(
            "#!/usr/bin/env python3\nprint('checked')\nraise SystemExit\n",
            (0, "checked\n", ""), id="bare-exit",
        ),
        pytest.param(
            "#!/usr/bin/env python3\nprint('checked')\nraise SystemExit('checker failed')\n",
            (1, "checked\n", "checker failed\n"), id="text-exit",
        ),
        pytest.param(
            "#!/usr/bin/env python3\nprint('checked')\n",
            (0, "checked\n", ""), id="fallthrough",
        ),
        pytest.param(
            "#!/bin/sh\nprintf 'checked\\n'\nprintf 'checker failed\\n' >&2\nexit 2\n",
            (2, "checked\n", "checker failed\n"), id="shell-fallback",
        ),
    ],
)
def test_preserves_bundled_checker_exit_status_and_output(
    density_fixer, tmp_path, monkeypatch, checker_source, expected,
):
    monkeypatch.setattr(density_fixer, "SCRIPT_DIR", tmp_path)
    checker = tmp_path / "check-density.py"
    checker.write_text(checker_source, encoding="utf-8")
    checker.chmod(0o755)

    result = density_fixer.run_checker([str(checker)], script_index=0)

    assert (result.returncode, result.stdout, result.stderr) == expected


def test_missing_bundled_checker_reports_its_path(density_fixer, tmp_path, monkeypatch):
    monkeypatch.setattr(density_fixer, "SCRIPT_DIR", tmp_path)
    checker = tmp_path / "check-density.py"

    with pytest.raises(FileNotFoundError) as error:
        density_fixer.run_checker([str(checker)], script_index=0)

    assert error.value.filename == str(checker)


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
