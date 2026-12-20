"""check.py's 128-byte cap on [Why] lines, measured in UTF-8
bytes across CLAUDE.md, every skill and bundled references."""

import pytest

from perf_check_support import (
    new_fixture,
    run_check_in_process as run_check,
    section_lines,
    strip_fixture_prefix,
    write_skill,
)

CAP = 128
SECTION = r"^## \[Why\] lines over "
CITATION = r" bytes \(>"
EM_DASH = chr(0x2014)
HEAD = "# Principles\n\n"
VERIFY = "- [Instruction] Verify everything you build.\n"
SHORT_WHY = "  - [Why] The cap binds rationale only.\n"
DEMO_HELPER_HEADER = '---\nname: demo-helper\ndescription: "Demo."\n---\n\n'


def marker_line_of_bytes(byte_count, marker):
    """One `[marker]` bullet of exactly `byte_count` bytes,
    newline excluded, padded with ASCII filler."""
    prefix = f"  - [{marker}] "
    return prefix + "x" * (byte_count - len(prefix)) + "\n"


def why_line_of_em_dashes(char_count):
    """A [Why] bullet of `char_count` characters padded with
    em dashes, which cost 3 bytes each in UTF-8."""
    prefix = "  - [Why] "
    return prefix + EM_DASH * (char_count - len(prefix)) + "\n"


def over_cap_citations(fixture, home):
    report = run_check(fixture, home).stdout
    return strip_fixture_prefix(section_lines(report, SECTION, CITATION), fixture)


def why_row(fixture, home):
    rows = [
        line
        for line in run_check(fixture, home).stdout.splitlines()
        if line.startswith("| [Why] lines over ")
    ]
    return "\n".join(rows)


def fixture_with_claude_md(root, body):
    return new_fixture(root, HEAD + body)


def fixture_with_over_cap_why_in_references(root):
    fixture = new_fixture(root, "# Principles\n")
    write_skill(fixture, "demo-helper", DEMO_HELPER_HEADER)
    reference = fixture / "skills" / "demo-helper" / "references" / "x.md"
    reference.parent.mkdir()
    reference.write_text(
        "# Extracted rule\n\n" + VERIFY + marker_line_of_bytes(CAP + 1, "Why"), encoding="utf-8"
    )
    return fixture


@pytest.mark.parametrize(
    ("body", "expected_citations"),
    [
        pytest.param(VERIFY + marker_line_of_bytes(CAP, "Why"), [], id="a Why of exactly 128 bytes"),
        pytest.param(
            VERIFY + marker_line_of_bytes(CAP + 1, "Why"),
            ["CLAUDE.md:4: 129 bytes (>128)"],
            id="a Why one byte over the cap",
        ),
        pytest.param(
            VERIFY + why_line_of_em_dashes(CAP),
            ["CLAUDE.md:4: 364 bytes (>128)"],
            id="128 characters of em dashes measured as 364 bytes",
        ),
        pytest.param(
            marker_line_of_bytes(300, "Instruction") + SHORT_WHY,
            [],
            id="a long Instruction line is not capped",
        ),
        pytest.param(
            VERIFY + SHORT_WHY + marker_line_of_bytes(300, "Example"),
            [],
            id="a long Example line is not capped",
        ),
        pytest.param(
            VERIFY + SHORT_WHY + "\n```\n" + marker_line_of_bytes(CAP + 1, "Why") + "```\n",
            ["CLAUDE.md:7: 129 bytes (>128)"],
            id="an over-cap Why inside a fenced block is still flagged",
        ),
    ],
)
def test_claude_md_why_lines_are_capped_in_bytes(tmp_path, fake_home, body, expected_citations):
    fixture = fixture_with_claude_md(tmp_path, body)

    assert over_cap_citations(fixture, fake_home) == expected_citations


def test_an_over_cap_why_in_an_ordinary_skill_is_flagged(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, "# Principles\n")
    write_skill(
        fixture, "demo-helper", DEMO_HELPER_HEADER + VERIFY + marker_line_of_bytes(CAP + 1, "Why")
    )

    assert over_cap_citations(fixture, fake_home) == [
        "skills/demo-helper/SKILL.md:7: 129 bytes (>128)"
    ]


def test_an_over_cap_why_moved_into_a_references_file_is_flagged(tmp_path, fake_home):
    fixture = fixture_with_over_cap_why_in_references(tmp_path)

    assert over_cap_citations(fixture, fake_home) == [
        "skills/demo-helper/references/x.md:4: 129 bytes (>128)"
    ]


def test_an_over_cap_why_in_a_references_file_reads_over_in_the_status_table(
    tmp_path, fake_home
):
    fixture = fixture_with_over_cap_why_in_references(tmp_path)

    assert why_row(fixture, fake_home) == "| [Why] lines over 128 bytes | 1 | 0 | OVER |"


@pytest.mark.parametrize(
    ("body", "expected_row"),
    [
        pytest.param(
            VERIFY + "  - [Why] Unverified beliefs compound.\n",
            "| [Why] lines over 128 bytes | 0 | 0 | OK |",
            id="a clean file counts zero",
        ),
        pytest.param(
            VERIFY
            + marker_line_of_bytes(CAP + 1, "Why")
            + "- [Instruction] Search before creating.\n"
            + marker_line_of_bytes(200, "Why"),
            "| [Why] lines over 128 bytes | 2 | 0 | OVER |",
            id="every over-cap Why is counted",
        ),
        pytest.param(
            VERIFY + marker_line_of_bytes(CAP + 1, "Why"),
            "| [Why] lines over 128 bytes | 1 | 0 | OVER |",
            id="one Why over the cap reads over",
        ),
        pytest.param(
            VERIFY + marker_line_of_bytes(CAP, "Why"),
            "| [Why] lines over 128 bytes | 0 | 0 | OK |",
            id="a Why exactly at the cap reads ok",
        ),
    ],
)
def test_the_status_row_counts_over_cap_why_lines(tmp_path, fake_home, body, expected_row):
    fixture = fixture_with_claude_md(tmp_path, body)

    assert why_row(fixture, fake_home) == expected_row


def test_an_over_cap_why_fails_the_run(tmp_path, fake_home):
    fixture = fixture_with_claude_md(tmp_path, VERIFY + marker_line_of_bytes(CAP + 1, "Why"))

    assert run_check(fixture, fake_home).returncode == 1
