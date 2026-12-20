"""check.py's `words-budget: off` / `lines-budget: off` switch
on bundled files: honored only on a flowchart.md, and itself a
failure on any other bundled file."""

from pathlib import Path

from perf_check_support import (
    MARKED_CLAUDE_MD,
    REAL_SKILL_MD,
    new_fixture,
    run_check_in_process as run_check,
    section_lines,
    words_line,
    write_skill,
)

SECTION = r"^## Bundled resources failing size or heading checks"
SKILL_NAME = "real-skill"


def write_bundled(fixture, relative_path, frontmatter_line, body):
    """skills/real-skill/<relative_path> holding
    `frontmatter_line` in YAML front matter, then `body`,
    beside a valid SKILL.md."""
    write_skill(fixture, SKILL_NAME, REAL_SKILL_MD)
    path = Path(fixture) / "skills" / SKILL_NAME / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{frontmatter_line}\n---\n\n{body}", encoding="utf-8")
    return path


def test_a_flowchart_with_words_budget_off_is_not_held_to_the_word_budget(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    write_bundled(fixture, "assets/flowchart.md", "words-budget: off", words_line(10) * 110)

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, SECTION) == []


def test_a_flowchart_with_lines_budget_off_is_not_held_to_the_line_budget(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    write_bundled(fixture, "assets/flowchart.md", "lines-budget: off", words_line(3) * 300)

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, SECTION) == []


def test_a_reference_over_the_word_budget_still_fails_despite_words_budget_off(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    body = "## Guide\n\n" + words_line(10) * 110
    write_bundled(fixture, "references/guide.md", "words-budget: off", body)

    result = run_check(fixture, fake_home)

    failing = section_lines(result.stdout, SECTION)
    assert len(failing) == 1
    assert failing[0].startswith(f"- {SKILL_NAME}/references/guide.md:")
    assert "words=" in failing[0]
    assert result.returncode == 1


def test_a_reference_within_every_budget_fails_for_carrying_words_budget_off(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    write_bundled(fixture, "references/guide.md", "words-budget: off", words_line(10) * 5)

    result = run_check(fixture, fake_home)

    failing = section_lines(result.stdout, SECTION)
    assert len(failing) == 1
    assert failing[0].startswith(f"- {SKILL_NAME}/references/guide.md:")
    assert "words-budget=off" in failing[0]
    assert result.returncode == 1
