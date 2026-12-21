"""A gate on this repo's own agents-cli tree: every CLAUDE.md,
skill, bundled reference and agent file meets check.py's
budgets. The fixture cases keep the gate falsifiable."""

import os
import re

from perf_check_support import (
    AGENTS_CLI_DIR,
    BRIEF_CLAUDE_MD,
    CHECK_SCRIPT,
    REAL_SKILL_MD,
    new_fixture,
    run_check,
    words_line,
    write_skill,
)

OFFENDING_LINE = re.compile(r"\| OVER \||^## |^- ")


def test_this_repos_agents_cli_tree_meets_every_instruction_budget(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(CHECK_SCRIPT.parent))
    from perf_check.report import run_report
    from perf_check.targets import resolve_targets

    status = run_report(resolve_targets(str(AGENTS_CLI_DIR), os.environ["HOME"]))
    output = capsys.readouterr()
    offending = [line for line in output.out.splitlines() if OFFENDING_LINE.search(line)]

    assert status == 0, "\n".join(offending)


def test_a_bundled_reference_over_its_word_budget_fails_and_is_named(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, BRIEF_CLAUDE_MD)
    write_skill(fixture, "real-skill", REAL_SKILL_MD)
    reference = fixture / "skills" / "real-skill" / "references" / "over-budget.md"
    reference.parent.mkdir()
    reference.write_text(words_line(1100), encoding="utf-8")

    result = run_check(fixture, fake_home)

    assert result.returncode == 1
    assert "real-skill/references/over-budget.md: words=1100" in result.stdout + result.stderr


def test_an_over_budget_file_inside_the_trash_bin_is_ignored(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, BRIEF_CLAUDE_MD)
    write_skill(fixture, "real-skill", REAL_SKILL_MD)
    trashed = fixture / "skills" / ".trash" / "old-skill" / "references" / "over-budget.md"
    trashed.parent.mkdir(parents=True)
    trashed.write_text(words_line(1100), encoding="utf-8")

    assert run_check(fixture, fake_home).returncode == 0
