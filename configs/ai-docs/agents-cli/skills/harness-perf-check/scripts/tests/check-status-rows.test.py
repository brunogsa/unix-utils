"""check.py's status-table rows for skill counts, CLAUDE.md size
and CLAUDE.md @path imports."""

import re

import pytest

from perf_check_support import (
    MARKED_CLAUDE_MD,
    new_fixture,
    run_check,
    run_check_in_process,
    table_row,
    write_skill_with_words,
)

SKILL_ROW = "Skills failing line/word checks (excl. synced/)"
CHARS_ROW = "CLAUDE.md chars"
IMPORT_ROW = "CLAUDE.md @path imports"
PADDING_LINE = "a" * 199 + "\n"


@pytest.fixture
def fixture(tmp_path):
    return new_fixture(tmp_path, MARKED_CLAUDE_MD)


def report_of(fixture, home):
    return run_check_in_process(fixture, home).stdout


def set_description(skill_md, description):
    text = skill_md.read_text(encoding="utf-8")
    replaced = re.sub(r"(?m)^description: .*$", f'description: "{description}"', text)
    skill_md.write_text(replaced, encoding="utf-8")


def append_claude_lines(fixture, *lines):
    claude_md = fixture / "CLAUDE.md"
    appended = "".join(f"{line}\n" for line in lines)
    claude_md.write_text(claude_md.read_text(encoding="utf-8") + appended, encoding="utf-8")


def pad_claude_md_to_chars(fixture, total_chars):
    """Append ASCII padding until CLAUDE.md holds exactly
    `total_chars` characters."""
    claude_md = fixture / "CLAUDE.md"
    text = claude_md.read_text(encoding="utf-8")
    missing = total_chars - len(text)
    padding = (PADDING_LINE * (missing // len(PADDING_LINE) + 1))[:missing]
    claude_md.write_text(text + padding, encoding="utf-8")


class TestSkillRows:
    def test_the_skill_count_row_reports_the_128_skill_cap(self, fixture, fake_home):
        write_skill_with_words(fixture, "small-skill", 100)

        assert table_row(report_of(fixture, fake_home), "Skill count") == (
            "| Skill count (excl. synced/) | 1 | 128 | OK |"
        )

    def test_a_skill_over_the_word_budget_counts_as_failing(self, fixture, fake_home):
        write_skill_with_words(fixture, "big-skill", 2100)
        write_skill_with_words(fixture, "small-skill", 100)

        assert table_row(report_of(fixture, fake_home), SKILL_ROW) == (
            f"| {SKILL_ROW} | 1 of 2 | 0 | OVER |"
        )

    def test_no_skill_fails_when_every_skill_is_within_budget(self, fixture, fake_home):
        write_skill_with_words(fixture, "small-skill", 100)

        assert table_row(report_of(fixture, fake_home), SKILL_ROW) == (
            f"| {SKILL_ROW} | 0 of 1 | 0 | OK |"
        )

    def test_a_skill_over_both_line_and_word_budgets_counts_once(self, fixture, fake_home):
        skill_md = write_skill_with_words(fixture, "long-skill", 2100)
        skill_md.write_text(skill_md.read_text(encoding="utf-8") + "x\n" * 600, encoding="utf-8")

        assert table_row(report_of(fixture, fake_home), SKILL_ROW) == (
            f"| {SKILL_ROW} | 1 of 1 | 0 | OVER |"
        )

    def test_a_skill_failing_only_the_description_budget_is_not_counted(
        self, fixture, fake_home
    ):
        skill_md = write_skill_with_words(fixture, "wordy-desc", 100)
        set_description(skill_md, "word " * 80)

        assert table_row(report_of(fixture, fake_home), SKILL_ROW) == (
            f"| {SKILL_ROW} | 0 of 1 | 0 | OK |"
        )

    def test_a_words_budget_override_past_the_ceiling_counts_as_failing(
        self, fixture, fake_home
    ):
        write_skill_with_words(fixture, "big-skill", 100, words_budget=4097)

        assert table_row(report_of(fixture, fake_home), SKILL_ROW) == (
            f"| {SKILL_ROW} | 1 of 1 | 0 | OVER |"
        )

    def test_a_multibyte_skill_description_is_measured_in_characters(self, fixture, fake_home):
        skill_md = write_skill_with_words(fixture, "accented-desc", 100)
        set_description(skill_md, "ç" * 200)

        assert table_row(report_of(fixture, fake_home), "Max skill desc chars") == (
            "| Max skill desc chars | 200 (accented-desc) | 250 | OK |"
        )


class TestClaudeMdChars:
    def test_a_claude_md_of_40001_characters_is_over(self, fixture, fake_home):
        pad_claude_md_to_chars(fixture, 40001)

        result = run_check(fixture, fake_home)

        assert table_row(result.stdout, CHARS_ROW) == f"| {CHARS_ROW} | 40001 | 40000 | OVER |"
        assert result.returncode == 1

    def test_a_claude_md_of_exactly_40000_characters_passes(self, fixture, fake_home):
        pad_claude_md_to_chars(fixture, 40000)

        result = run_check(fixture, fake_home)

        assert table_row(result.stdout, CHARS_ROW) == f"| {CHARS_ROW} | 40000 | 40000 | OK |"
        assert result.returncode == 0

    def test_multibyte_claude_md_text_is_measured_in_characters(self, fixture, fake_home):
        base_chars = len((fixture / "CLAUDE.md").read_text(encoding="utf-8"))
        append_claude_lines(fixture, *["ção→x"] * 10)

        assert table_row(report_of(fixture, fake_home), CHARS_ROW) == (
            f"| {CHARS_ROW} | {base_chars + 60} | 40000 | OK |"
        )


class TestClaudeMdImports:
    def test_a_bare_at_path_line_is_an_import_that_fails(self, fixture, fake_home):
        append_claude_lines(fixture, "@README")

        result = run_check(fixture, fake_home)

        assert table_row(result.stdout, IMPORT_ROW) == f"| {IMPORT_ROW} | 1 | 0 | OVER |"
        assert result.returncode == 1

    def test_an_at_path_mid_sentence_is_an_import(self, fixture, fake_home):
        append_claude_lines(fixture, "see @docs/x.md here")

        assert table_row(report_of(fixture, fake_home), IMPORT_ROW) == (
            f"| {IMPORT_ROW} | 1 | 0 | OVER |"
        )

    def test_the_follow_up_section_names_each_import_line_once(self, fixture, fake_home):
        append_claude_lines(fixture, "@README", "plain line", "see @docs/x.md here")

        report = report_of(fixture, fake_home)
        report_lines = report.splitlines()

        assert table_row(report, IMPORT_ROW) == f"| {IMPORT_ROW} | 2 | 0 | OVER |"
        assert sum("line 5: @README" in line for line in report_lines) == 1
        assert sum("line 7: see @docs/x.md here" in line for line in report_lines) == 1

    @pytest.mark.parametrize(
        "lines",
        [
            pytest.param(
                ["Write `@README` to keep the text literal."],
                id="an at-path inside inline backticks",
            ),
            pytest.param(
                ["```", "@docs/x.md", "```", "~~~", "@docs/y.md", "~~~"],
                id="an at-path inside backtick and tilde fenced blocks",
            ),
            pytest.param(
                [
                    "Write to user@example.com for access.",
                    "Run `claude plugin install <name>@<marketplace>` once.",
                    'Use `git add "${files[@]}"` for many paths.',
                ],
                id="an email address or an at-sign placeholder in code",
            ),
            pytest.param([], id="a clean CLAUDE.md"),
        ],
    )
    def test_text_that_only_looks_like_an_import_is_not_counted(
        self, fixture, fake_home, lines
    ):
        append_claude_lines(fixture, *lines)

        result = run_check_in_process(fixture, fake_home)

        assert table_row(result.stdout, IMPORT_ROW) == f"| {IMPORT_ROW} | 0 | 0 | OK |"
        assert result.returncode == 0

    def test_an_import_after_a_closed_fence_is_counted(self, fixture, fake_home):
        append_claude_lines(fixture, "```", "inside", "```", "@README")

        assert table_row(report_of(fixture, fake_home), IMPORT_ROW) == (
            f"| {IMPORT_ROW} | 1 | 0 | OVER |"
        )
