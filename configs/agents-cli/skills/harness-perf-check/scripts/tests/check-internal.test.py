import pytest

from perf_check_support import (
    new_fixture,
    run_check_in_process as run_check,
    table_row,
    words_line,
    write_skill,
    write_skill_with_words,
)


def write(root, relative, body):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    return path


@pytest.mark.parametrize("words,exit_code", [(2048, 0), (2049, 1)])
def test_internal_packages_count_only_against_authored_and_resource_budgets(tmp_path, fake_home, words, exit_code):
    root = new_fixture(tmp_path)
    write_skill(root, "read", "---\nname: read\ndescription: Read.\n---\n[Check](../../internal-skills/check/SKILL.md)")
    package = write_skill_with_words(root, "check", words).parent
    (root / "internal-skills").mkdir()
    package.rename(root / "internal-skills/check")

    result = run_check(root, fake_home)

    assert table_row(result.stdout, "Skill count") == "| Skill count (excl. synced/) | 2 | 128 | OK |"
    assert table_row(result.stdout, "Model-invocable skill count") == "| Model-invocable skill count | 1 | 90 | OK |"
    assert table_row(result.stdout, "Combined instruction load") == "| Combined instruction load | 2 | 512 | OK |"
    assert result.returncode == exit_code, result
    if exit_code:
        assert "check: words=2049(>2048)" in result.stdout


def test_over_budget_internal_references_are_reported_once(tmp_path, fake_home):
    root = new_fixture(tmp_path)
    write_skill(root, "read", "---\nname: read\ndescription: Read.\n---\n[Check](../../internal-skills/check/SKILL.md)")
    write(
        root, "internal-skills/check/SKILL.md",
        "---\nname: check\ndescription: Check.\n---\n[Guide](references/guide.md)",
    )
    write(root, "internal-skills/check/references/guide.md", "## Guide\n" + words_line(11) * 93)

    result = run_check(root, fake_home)

    assert result.returncode == 1, result
    assert result.stdout.count("check/references/guide.md: words=1025(>1024)") == 1
