from perf_check_support import (
    BRIEF_CLAUDE_MD,
    new_fixture,
    run_check_in_process as run_check,
    words_line,
)


def write_format(fixture, name, body):
    path = fixture / "formats" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_format_limits_include_the_boundary_and_ignore_unrelated_files(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, BRIEF_CLAUDE_MD)
    write_format(fixture, "task.md", words_line(16) * 32)
    write_format(fixture, "spec/FORMAT.md", "## Spec\n" + words_line(14) * 73)
    write_format(fixture, "spec/assets/template.md", "line\n\n" * 256)
    for name in ("plan/template.txt", ".trash/old.md", "synced/vendor.md"):
        write_format(fixture, name, "line\n" * 257)

    result = run_check(fixture, fake_home)

    assert result.returncode == 0, result.stdout
    assert "0 of 3" in result.stdout


def test_installed_skills_report_each_format_overage_once(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, BRIEF_CLAUDE_MD)
    target = tmp_path / "installed"
    (target / ".claude").mkdir(parents=True)
    (target / "CLAUDE.md").symlink_to(fixture / "CLAUDE.md")
    (target / ".claude" / "skills").symlink_to(fixture / "skills")
    write_format(fixture, "task.md", words_line(9) * 57)
    write_format(fixture, "plan/FORMAT.md", "## Plan\n" + words_line(11) * 93)
    write_format(fixture, "plan/assets/template.md", "line\n" * 257)

    result = run_check(target, fake_home)

    assert result.returncode == 1
    assert "3 of 3" in result.stdout
    assert "- formats/task.md: no-'## '-headings(words=513>512)" in result.stdout
    assert "- formats/plan/FORMAT.md: words=1025(>1024)" in result.stdout
    assert "- formats/plan/assets/template.md: lines=257(>256)" in result.stdout
