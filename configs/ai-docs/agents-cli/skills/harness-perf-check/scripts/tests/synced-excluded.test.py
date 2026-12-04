"""check.py leaves Anthropic's synced-skills bucket and
git-ignored folders under skills/ out of every measurement.

Only the three readings such a file can pollute are asserted:
skill count, the bundled-file denominator and the density
total. The fixtures trip other budgets too, so exit codes are
not asserted."""

import subprocess

from perf_check_support import (
    REAL_SKILL_MD,
    new_fixture,
    row_cell,
    run_check,
    table_row,
    words_line,
    write_skill,
)

OVER_DENSITY_INSTRUCTION = "- [Instruction] " + "x" * 260 + "\n"


def write_file(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def synced_fixture(root):
    """An authored skill plus a synced bucket whose SKILL.md
    breaks the density cap and whose reference breaks the
    bundled budgets, so a missing prune shows in every row."""
    fixture = new_fixture(root, "# Principles\n")
    write_skill(fixture, "real-skill", REAL_SKILL_MD)
    write_file(fixture / "skills" / "real-skill" / "references" / "ok.md", "ok reference content\n")
    upstream = fixture / "skills" / "synced" / "bucket-abc123" / "fake-upstream"
    write_file(
        upstream / "SKILL.md",
        '---\nname: fake-upstream\ndescription: "Fake."\n---\n\n' + OVER_DENSITY_INSTRUCTION,
    )
    write_file(upstream / "references" / "huge.md", words_line(1100))
    return fixture


def ignored_fixture(root):
    """The synced fixture inside a git work tree that ignores
    a whole skill dir and a runtime folder of the authored
    skill."""
    fixture = synced_fixture(root)
    skills = fixture / "skills"
    write_file(
        skills / "ignored-skill" / "SKILL.md",
        '---\nname: ignored-skill\ndescription: "Ignored."\n---\n\n' + OVER_DENSITY_INSTRUCTION,
    )
    write_file(skills / "ignored-skill" / "references" / "huge.md", words_line(1100))
    write_file(skills / "real-skill" / "learning-store" / "references" / "huge.md", words_line(1100))
    write_file(fixture / ".gitignore", "skills/ignored-skill/\nskills/real-skill/learning-store/\n")
    subprocess.run(["git", "-C", str(fixture), "init", "-q"], check=True)
    return fixture


def skill_count_cell(report):
    return row_cell(table_row(report, "Skill count"), 2).replace(" ", "")


def bundled_cell(report):
    return row_cell(table_row(report, "Bundled files failing"), 2)


def density_total_line(report):
    totals = [line for line in report.splitlines() if line.startswith("Total violations:")]
    return "\n".join(totals)


def test_the_skill_count_leaves_out_the_synced_bucket(tmp_path, fake_home):
    report = run_check(synced_fixture(tmp_path), fake_home).stdout

    assert skill_count_cell(report) == "1"


def test_the_bundled_denominator_leaves_out_the_synced_reference(tmp_path, fake_home):
    report = run_check(synced_fixture(tmp_path), fake_home).stdout

    assert bundled_cell(report) == "0 of 1"


def test_the_density_total_leaves_out_the_synced_skill_md(tmp_path, fake_home):
    report = run_check(synced_fixture(tmp_path), fake_home).stdout

    assert density_total_line(report) == "Total violations: 0 (OK)"


def test_files_inside_git_ignored_folders_under_skills_are_never_measured(tmp_path, fake_home):
    report = run_check(ignored_fixture(tmp_path), fake_home).stdout

    assert skill_count_cell(report) == "1"
    assert bundled_cell(report) == "0 of 1"
    assert density_total_line(report) == "Total violations: 0 (OK)"
