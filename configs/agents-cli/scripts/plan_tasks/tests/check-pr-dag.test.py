import importlib.util
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_tasks_cli_support as support

LONG_PROSE = "\n".join(
    f"Rollout note {i}: the legacy consumer keeps draining its backlog meanwhile."
    for i in range(1, 3001)
)


def write_plan(tmp_path, name, body):
    return support.write_plan(tmp_path, name, "PR Breakdown", body)


def run_script(tmp_path, plan_path):
    return support.run_cli_in_process(tmp_path, "check-pr-dag.py", plan_path)


@pytest.fixture
def check_pr_dag(monkeypatch):
    spec = importlib.util.spec_from_file_location("check-pr-dag", support.SCRIPTS_DIR / "check-pr-dag.py")
    return support.load_cli_module(spec, monkeypatch).main


def test_help_shows_how_to_validate_pr_dependencies(check_pr_dag, capsys):
    assert check_pr_dag(["--help"]) == 0
    assert "  read-plan-tasks.py validate-prs <plan-file>" in capsys.readouterr().out.splitlines()


class TestValidGraphs:
    def test_should_pass_when_every_pr_dependency_resolves_to_a_real_non_cyclic_pr_label(self, tmp_path):
        plan = write_plan(tmp_path, "happy-resolves", """\
1. **PR-1** - Naming and validators. Tasks: 1, 2, 3. Depends on: none.
2. **PR-2** - Worktree hygiene. Tasks: 4. Depends on: none.
3. **PR-3** - Core loop. Tasks: 5, 6. Depends on: PR-1, PR-2.
4. **PR-4** - Diamond merge. Tasks: 7. Depends on: PR-3.""")

        assert support.run_cli(tmp_path, "check-pr-dag.py", plan).returncode == 0

    def test_should_pass_when_every_pr_is_independent(self, tmp_path):
        plan = write_plan(tmp_path, "independent", """\
1. **PR-1** - First slice. Tasks: 1. Depends on: none.
2. **PR-2** - Second slice. Tasks: 2. Depends on: none.
3. **PR-3** - Third slice. Tasks: 3. Depends on: none.""")

        assert run_script(tmp_path, plan).returncode == 0

    def test_should_pass_when_a_plan_writing_one_heading_per_pr_has_every_dependency_resolve(
        self, tmp_path, check_pr_dag
    ):
        plan = write_plan(tmp_path, "happy-heading-grammar", """\
### PR-1. Naming and validators

**Depends on**: none

### PR-2. [Done] Core loop

**Depends on**: PR-1

Sequenced behind the validators so the riskiest conversion lands on a checked base.""")

        assert check_pr_dag([str(plan)]) == 0

    def test_should_pass_when_a_heading_per_pr_plan_runs_very_long_after_its_first_pr_heading(self, tmp_path):
        plan = write_plan(
            tmp_path,
            "heading-grammar-long",
            "### PR-1. Naming and validators\n\n**Depends on**: none\n\n" + LONG_PROSE,
        )

        assert run_script(tmp_path, plan).returncode == 0

    def test_should_ignore_a_cyclic_pr_entry_quoted_inside_a_fenced_example(self, tmp_path):
        plan = write_plan(tmp_path, "fenced-cyclic-entry", """\
1. **PR-1** - First. Tasks: 1. Depends on: none.

An entry is written like:
```
2. **PR-2** - Example. Tasks: 2. Depends on: PR-2.
```

2. **PR-2** - Second. Tasks: 2. Depends on: PR-1.""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert result.stderr == ""


class TestEscapes:
    def test_should_pass_when_the_plan_reads_single_pr(self, tmp_path):
        plan = tmp_path / "single-pr.md"
        plan.write_text("## PR Breakdown\n\nSingle PR.\n", encoding="utf-8")

        assert run_script(tmp_path, plan).returncode == 0

    def test_should_pass_when_the_plan_reads_the_n_a_escape_for_a_no_pr_repo(self, tmp_path):
        plan = tmp_path / "n-a-escape.md"
        plan.write_text(
            "## PR Breakdown\n\nN/A - sole-maintainer repo commits directly to master, no PR is opened.\n",
            encoding="utf-8",
        )

        assert run_script(tmp_path, plan).returncode == 0

    def test_should_pass_when_the_n_a_escape_is_followed_by_a_very_long_explanation(self, tmp_path):
        plan = write_plan(
            tmp_path,
            "n-a-long-explanation",
            "N/A - sole-maintainer repo commits directly to master.\n\n" + LONG_PROSE,
        )

        assert run_script(tmp_path, plan).returncode == 0

    def test_should_still_validate_pr_entries_that_follow_an_n_a_written_in_place_of_the_diagram(
        self, tmp_path, check_pr_dag
    ):
        plan = write_plan(tmp_path, "n-a-then-cycle", """\
N/A - no PR dependencies

1. **PR-1** - First. Tasks: 1. Depends on: PR-2.
2. **PR-2** - Second. Tasks: 2. Depends on: PR-1.""")

        assert check_pr_dag([str(plan)]) == 1

    def test_should_fail_when_the_section_has_prose_but_no_pr_entries_and_no_escape(self, tmp_path):
        plan = tmp_path / "malformed.md"
        plan.write_text(
            "## PR Breakdown\n\nWe will ship this in a couple of pull requests, details TBD.\n",
            encoding="utf-8",
        )

        assert run_script(tmp_path, plan).returncode == 2


class TestBrokenGraphs:
    def test_should_detect_a_two_pr_cycle_when_pr_1_and_pr_2_depend_on_each_other(self, tmp_path):
        plan = write_plan(tmp_path, "cycle", """\
1. **PR-1** - First. Tasks: 1. Depends on: PR-2.
2. **PR-2** - Second. Tasks: 2. Depends on: PR-1.""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr != ""

    def test_should_detect_a_cycle_between_two_prs_written_as_headings(self, tmp_path, check_pr_dag):
        plan = write_plan(tmp_path, "cycle-heading-grammar", """\
### PR-1. First

**Depends on**: PR-2

### PR-2. Second

**Depends on**: PR-1""")

        assert check_pr_dag([str(plan)]) == 1

    def test_should_detect_a_dangling_reference_to_a_pr_label_absent_from_the_pr_breakdown(self, tmp_path):
        plan = write_plan(tmp_path, "dangling", """\
1. **PR-1** - First. Tasks: 1. Depends on: none.
2. **PR-2** - Second. Tasks: 2. Depends on: PR-9.""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr != ""

    def test_should_detect_a_duplicate_label_when_two_pr_entries_share_the_same_pr_label(self, tmp_path):
        plan = write_plan(tmp_path, "duplicate", """\
1. **PR-1** - First. Tasks: 1. Depends on: none.
2. **PR-1** - Duplicate label. Tasks: 2. Depends on: none.""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr != ""
