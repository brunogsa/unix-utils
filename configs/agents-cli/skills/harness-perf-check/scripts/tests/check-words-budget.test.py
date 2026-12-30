import pytest

from perf_check_support import (
    MARKED_CLAUDE_MD,
    new_fixture,
    run_check_in_process as run_check,
    section_lines,
    words_line,
    write_skill,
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


@pytest.mark.parametrize(
    "words,expected_issues,exit_code",
    [
        pytest.param(8192, [], 0, id="at-budget"),
        pytest.param(8193, ["- implement: words=8193(>8192 (override; default=2048))"], 1, id="one-over"),
    ],
)
def test_implement_can_use_up_to_8192_words_with_an_explicit_budget(
    tmp_path, fake_home, words, expected_issues, exit_code,
):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    header = "---\nname: implement\ndescription: Demo skill.\nwords-budget: 8192\n---\n"
    full_lines, remaining_words = divmod(words - len(header.split()), 20)
    write_skill(fixture, "implement", header + words_line(20) * full_lines + words_line(remaining_words))

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, SECTION) == expected_issues
    assert result.returncode == exit_code


def test_implement_cannot_declare_more_than_8192_words_even_with_short_content(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, MARKED_CLAUDE_MD)
    write_skill_with_words(fixture, "implement", 3000, words_budget=8193)

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, SECTION) == [
        "- implement: words-budget=8193(>8192 ceiling; SKILL.md override)"
    ]
    assert result.returncode == 1
