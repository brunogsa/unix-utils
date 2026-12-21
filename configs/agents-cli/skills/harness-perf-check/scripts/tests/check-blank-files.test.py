"""check.py over whitespace-only files: each still gets a report
row measuring zero, never a crash or a dropped row."""

from perf_check_support import BRIEF_CLAUDE_MD, REAL_SKILL_MD, new_fixture, run_check, write_skill

BLANK = "\n   \n\t\n"


def blank_file_fixture(root):
    fixture = new_fixture(root, BRIEF_CLAUDE_MD)
    write_skill(fixture, "real-skill", REAL_SKILL_MD)
    (fixture / "skills" / "real-skill" / "references").mkdir()
    return fixture


def combined_output(result):
    return result.stdout + result.stderr


def test_a_blank_claude_md_reports_zero_lines_and_fails_as_unmigrated(tmp_path, fake_home):
    fixture = blank_file_fixture(tmp_path)
    (fixture / "CLAUDE.md").write_text(BLANK, encoding="utf-8")

    result = run_check(fixture, fake_home)

    assert result.returncode == 1
    assert "| CLAUDE.md non-blank lines | 0 |" in combined_output(result)
    assert "| CLAUDE.md [Instruction] count | 0 |" in combined_output(result)


def test_a_blank_skill_md_passes_its_line_and_word_checks(tmp_path, fake_home):
    fixture = blank_file_fixture(tmp_path)
    (fixture / "skills" / "real-skill" / "SKILL.md").write_text(BLANK, encoding="utf-8")

    result = run_check(fixture, fake_home)

    assert "| Skills failing line/word checks (excl. synced/) | 0 of 1 |" in combined_output(result)
    assert result.returncode == 0


def test_a_blank_bundled_reference_passes_its_size_and_heading_checks(tmp_path, fake_home):
    fixture = blank_file_fixture(tmp_path)
    reference = fixture / "skills" / "real-skill" / "references" / "blank.md"
    reference.write_text(BLANK, encoding="utf-8")

    result = run_check(fixture, fake_home)

    expected_row = (
        "| Bundled files failing size or heading checks"
        " (references/ + assets/ + formats/, excl. synced/) | 0 of 1 |"
    )
    assert expected_row in combined_output(result)
    assert result.returncode == 0
