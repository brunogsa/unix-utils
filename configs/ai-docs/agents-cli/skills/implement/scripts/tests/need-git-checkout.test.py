import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import implement_cli_support as support


def write_plan(tmp_path, slug, body):
    path = tmp_path / f"plan_{slug}.md"
    path.write_text(f"## PR Breakdown\n\n{body}\n", encoding="utf-8")
    return path


def run_script(tmp_path, plan, pr_label):
    return support.run_cli(tmp_path, "need-git-checkout.py", plan, pr_label)


class TestFirstRunOnADagRoot:
    def test_should_say_no_checkout_is_needed_on_the_first_run_targeting_a_dag_root_pr(self, tmp_path):
        plan = write_plan(tmp_path, "happy-root", """\
1. **PR-1** - Naming and validators. Tasks: 1, 2, 3. Depends on: none.
2. **PR-2** - Core loop. Tasks: 4, 5. Depends on: PR-1.""")

        result = run_script(tmp_path, plan, "PR-1")

        assert result.returncode == 0
        assert result.stdout.rstrip("\n") == "no"


class TestCheckoutNeeded:
    def test_should_say_checkout_is_needed_once_an_earlier_pr_recorded_its_branch_on_the_plan(self, tmp_path):
        plan = write_plan(tmp_path, "happy-completed-batch", """\
1. **[Done] PR-1** - Naming and validators. Tasks: 1, 2, 3. Depends on: none. Branch: `feat-foo/pr1`.
2. **PR-2** - Core loop. Tasks: 4, 5. Depends on: none.""")

        result = run_script(tmp_path, plan, "PR-2")

        assert result.returncode == 0
        assert result.stdout.rstrip("\n") == "yes"

    def test_should_say_checkout_is_needed_on_the_first_run_when_the_targeted_pr_has_a_parent(self, tmp_path):
        plan = write_plan(tmp_path, "corner-dependent-first-run", """\
1. **PR-1** - Naming and validators. Tasks: 1, 2, 3. Depends on: none.
2. **PR-2** - Core loop. Tasks: 4, 5. Depends on: PR-1.""")

        result = run_script(tmp_path, plan, "PR-2")

        assert result.returncode == 0
        assert result.stdout.rstrip("\n") == "yes"


class TestFailures:
    def test_should_fail_with_a_diagnostic_when_the_pr_label_is_absent_from_the_pr_breakdown(self, tmp_path):
        plan = write_plan(tmp_path, "failure-absent-label", """\
1. **PR-1** - First slice. Tasks: 1. Depends on: none.
2. **PR-2** - Second slice. Tasks: 2. Depends on: PR-1.""")

        result = run_script(tmp_path, plan, "PR-9")

        assert result.returncode == 1
        assert result.stderr != ""
