"""check.py's SKILL.md word budget: 2048 words by default, a
`words-budget:` override up to a 4096-word ceiling."""

from perf_check_support import (
    MARKED_CLAUDE_MD,
    new_fixture,
    run_check_in_process as run_check,
    section_lines,
    write_skill_with_words,
)

SECTION = r"^## Skills exceeding budgets"


def test_a_skill_of_2048_words_meets_the_default_budget(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    write_skill_with_words(fixture, "plain-skill", 2048)

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, SECTION) == []
    assert result.returncode == 0


def test_a_skill_of_2049_words_fails_the_default_budget(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    write_skill_with_words(fixture, "plain-skill", 2049)

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, SECTION) == ["- plain-skill: words=2049(>2048)"]
    assert result.returncode == 1


def test_a_words_budget_override_of_exactly_4096_is_accepted(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    write_skill_with_words(fixture, "big-skill", 3000, words_budget=4096)

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, SECTION) == []
    assert result.returncode == 0


def test_a_words_budget_override_past_the_4096_ceiling_is_named_and_fails(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    write_skill_with_words(fixture, "big-skill", 3000, words_budget=4097)

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, SECTION) == [
        "- big-skill: words-budget=4097(>4096 ceiling; SKILL.md override)"
    ]
    assert result.returncode == 1
