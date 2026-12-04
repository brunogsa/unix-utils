"""check.py flags SKILL.md body bullets scoped to one tool -
"In Codex, ...", "Under Claude Code, ..." - since skill-standards
keeps a SKILL.md body tool-neutral and moves per-tool steps to
references/claude-code.md or references/codex.md."""

import pytest

from perf_check_support import (
    BRIEF_CLAUDE_MD,
    new_fixture,
    row_cell,
    run_check,
    section_lines,
    strip_fixture_prefix,
    table_row,
    write_skill,
)

ROW_LABEL = "SKILL.md bullets naming one tool"
SECTION = r"^## SKILL\.md bullets naming one tool"
HEADER = '---\nname: {name}\ndescription: "Demo."\n---\n\n'
CODEX_BULLET = "- [Instruction] In Codex, run `run-tasklist.py add` for each task.\n"


def skill_text(name, body):
    return HEADER.format(name=name) + body


def write_file(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def fixture_with_body(root, body):
    fixture = new_fixture(root, BRIEF_CLAUDE_MD)
    write_skill(fixture, "track-work", skill_text("track-work", body))
    return fixture


def vendor_row_count(fixture, home):
    return row_cell(table_row(run_check(fixture, home).stdout, ROW_LABEL), 2)


def vendor_sites(fixture, home):
    report = run_check(fixture, home).stdout
    return strip_fixture_prefix(section_lines(report, SECTION), fixture)


class TestFlaggedBullets:
    @pytest.mark.parametrize(
        "bullet",
        [
            pytest.param(CODEX_BULLET, id="In Codex"),
            pytest.param("- [Example] Under Claude Code, call TaskCreate per task.\n", id="Under Claude Code"),
            pytest.param("- [Instruction] Record each task. On Codex, append it to tasklist.md.\n", id="mid-bullet On Codex"),
            pytest.param("  - For Claude Code, pass the Task tool its subject.\n", id="nested For Claude Code"),
        ],
    )
    def test_a_body_bullet_scoped_to_one_tool_is_cited_by_file_and_line(self, tmp_path, fake_home, bullet):
        fixture = fixture_with_body(tmp_path, "- [Instruction] Keep one task list.\n" + bullet)

        assert vendor_sites(fixture, fake_home) == ["- skills/track-work/SKILL.md:7"]

    def test_the_row_counts_the_flagged_bullets_and_reads_over(self, tmp_path, fake_home):
        fixture = fixture_with_body(tmp_path, CODEX_BULLET)
        row = table_row(run_check(fixture, fake_home).stdout, ROW_LABEL)

        assert (row_cell(row, 2), row_cell(row, 3), row_cell(row, 4)) == ("1", "0", "OVER")

    def test_a_flagged_bullet_fails_the_run(self, tmp_path, fake_home):
        fixture = fixture_with_body(tmp_path, CODEX_BULLET)

        assert run_check(fixture, fake_home).returncode == 1


class TestIgnoredText:
    def test_the_same_bullet_moved_to_references_codex_md_passes(self, tmp_path, fake_home):
        fixture = fixture_with_body(tmp_path, "- [Instruction] Keep one task list.\n")
        write_file(fixture / "skills" / "track-work" / "references" / "codex.md", "# Codex\n\n" + CODEX_BULLET)

        assert vendor_row_count(fixture, fake_home) == "0"

    def test_a_bullet_naming_a_tool_as_a_noun_passes(self, tmp_path, fake_home):
        fixture = fixture_with_body(tmp_path, "- [Instruction] Check the Claude Code docs and the Codex changelog first.\n")

        assert vendor_row_count(fixture, fake_home) == "0"

    def test_a_pointer_bullet_to_the_per_tool_reference_passes(self, tmp_path, fake_home):
        pointer = "- [Instruction] Under Codex, read [references/codex.md](references/codex.md) for the commands.\n"
        fixture = fixture_with_body(tmp_path, pointer)

        assert vendor_row_count(fixture, fake_home) == "0"

    def test_scoped_prose_outside_a_bullet_passes(self, tmp_path, fake_home):
        fixture = fixture_with_body(tmp_path, "In Codex, the task list lives in a file.\n")

        assert vendor_row_count(fixture, fake_home) == "0"

    def test_a_scoped_bullet_in_a_synced_skill_is_not_counted(self, tmp_path, fake_home):
        fixture = fixture_with_body(tmp_path, "- [Instruction] Keep one task list.\n")
        upstream = fixture / "skills" / "synced" / "bucket-abc123" / "fake-upstream" / "SKILL.md"
        write_file(upstream, skill_text("fake-upstream", CODEX_BULLET))

        assert vendor_row_count(fixture, fake_home) == "0"
