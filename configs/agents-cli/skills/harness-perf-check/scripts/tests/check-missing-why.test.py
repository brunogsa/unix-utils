"""check.py's CRITICAL-without-[Why] section: a CRITICAL
[Instruction] needs a [Why] within its next 3 non-blank lines,
before the next [Instruction]."""

import pytest

from perf_check_support import (
    new_fixture,
    run_check_in_process as run_check,
    section_lines,
    strip_fixture_prefix,
    write_skill,
)

SECTION = r"^## CRITICAL \[Instruction\] lines with no \[Why\]"
CRITICAL_VERIFY = "- [Instruction] CRITICAL: Verify everything you build.\n"
STANDARDS_SKILL_MD = (
    '---\nname: demo-standards\ndescription: "Demo."\n---\n\n'
    "- [Instruction] CRITICAL: Never bundle unrelated changes.\n"
)
HELPER_SKILL_MD = STANDARDS_SKILL_MD.replace("demo-standards", "demo-helper")


def missing_why_rows(fixture, home):
    report = run_check(fixture, home).stdout
    return strip_fixture_prefix(section_lines(report, SECTION), fixture)


@pytest.mark.parametrize(
    ("body", "expected_rows"),
    [
        pytest.param(
            CRITICAL_VERIFY + "  - [Why] Unverified beliefs compound.\n",
            [],
            id="a CRITICAL followed by its Why is not flagged",
        ),
        pytest.param(
            CRITICAL_VERIFY,
            ["- CLAUDE.md:3"],
            id="a CRITICAL with no Why at all is flagged",
        ),
        pytest.param(
            CRITICAL_VERIFY
            + "  - [Example] Dry-run before you start.\n\n"
            + "  - [Example] Grep the file before claiming a count.\n\n"
            + "  - [Why] Unverified beliefs compound.\n",
            [],
            id="a Why on the third non-blank line, blank lines between, is accepted",
        ),
        pytest.param(
            CRITICAL_VERIFY
            + "  - [Example] Dry-run before you start.\n"
            + "  - [Example] Grep the file before claiming a count.\n"
            + "  - [Example] Re-read the code on contradiction.\n"
            + "  - [Why] Unverified beliefs compound.\n",
            ["- CLAUDE.md:3"],
            id="a Why on the fourth non-blank line arrives too late",
        ),
        pytest.param(
            CRITICAL_VERIFY
            + "- [Instruction] Highlight assumptions.\n"
            + "  - [Why] Unspoken assumptions drive the wrong outcome.\n",
            ["- CLAUDE.md:3"],
            id="the next Instruction closes the window, so its Why never counts",
        ),
        pytest.param(
            "- [Instruction] Load the skill-standards skill before editing.\n"
            + "  - [Why] It holds the CRITICAL marker-authoring rules.\n",
            [],
            id="a Why mentioning the word CRITICAL makes nothing critical",
        ),
        pytest.param(
            "- [Instruction] Highlight assumptions.\n",
            [],
            id="a non-critical Instruction needs no Why",
        ),
    ],
)
def test_claude_md_critical_instructions_need_a_why_close_by(
    tmp_path, fake_home, body, expected_rows
):
    fixture = new_fixture(tmp_path, "# Principles\n\n" + body)

    assert missing_why_rows(fixture, fake_home) == expected_rows


def test_a_standards_skill_critical_with_no_why_is_flagged(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, "# Principles\n")
    write_skill(fixture, "demo-standards", STANDARDS_SKILL_MD)

    assert missing_why_rows(fixture, fake_home) == ["- skills/demo-standards/SKILL.md:6"]


def test_an_ordinary_skill_critical_with_no_why_is_not_audited(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, "# Principles\n")
    write_skill(fixture, "demo-helper", HELPER_SKILL_MD)

    assert missing_why_rows(fixture, fake_home) == []


def test_every_offending_site_across_claude_md_and_standards_skills_is_listed(
    tmp_path, fake_home
):
    fixture = new_fixture(
        tmp_path,
        "# Principles\n\n"
        + CRITICAL_VERIFY
        + "- [Instruction] CRITICAL: Search before creating.\n",
    )
    write_skill(fixture, "demo-standards", STANDARDS_SKILL_MD)

    assert missing_why_rows(fixture, fake_home) == [
        "- CLAUDE.md:3",
        "- CLAUDE.md:4",
        "- skills/demo-standards/SKILL.md:6",
    ]
