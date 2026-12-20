import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import implement_cli_support as support

sys.path.insert(0, str(support.SCRIPTS_DIR.parents[2] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
SCRIPT = support.SCRIPTS_DIR / "resolve-task-order.py"

CANONICAL_GRAMMAR_ERROR = (
    "error: unparsable **Depends on** field in: Task 2\n"
    "  canonical grammar: '**Depends on**: none', or a bare '**Depends on**:' line followed by either"
    " a lone '- none' bullet or one '- Task N' bullet per dependency (never both)"
)


def task(task_id, title, *deps):
    if not deps:
        return f"### {task_id}. {title}\n\n**Depends on**: none"
    bullets = "\n".join(f"- Task {dep}" for dep in deps)
    return f"### {task_id}. {title}\n\n**Depends on**:\n{bullets}"


def write_plan(tmp_path, name, *tasks):
    path = tmp_path / f"{name}.md"
    path.write_text("## Task Breakdown\n\n" + "\n\n".join(tasks) + "\n", encoding="utf-8")
    return path


def order(tmp_path, plan, task_ids):
    return run_python_cli(SCRIPT, plan, task_ids, env=support.isolated_env(tmp_path))


def verify(tmp_path, plan, task_ids, candidate_order):
    return run_python_cli(SCRIPT, "--verify", plan, task_ids, candidate_order, env=support.isolated_env(tmp_path))


def printed_order(result):
    return result.stdout.rstrip("\n")


class TestOrder:
    def test_should_print_a_linear_order_for_a_simple_chain_of_dependencies(self, tmp_path):
        plan = write_plan(tmp_path, "chain", task(1, "First task"), task(2, "Second task", 1), task(3, "Third task", 2))

        result = support.run_cli(tmp_path, "resolve-task-order.py", plan, "1, 2, 3")

        assert result.returncode == 0
        assert printed_order(result) == "1, 2, 3"

    def test_should_print_a_linear_order_for_a_fork_where_one_task_has_two_independent_children(self, tmp_path):
        plan = write_plan(tmp_path, "fork", task(1, "First task"), task(2, "Second task", 1), task(3, "Third task", 1))

        result = order(tmp_path, plan, "1, 2, 3")

        assert result.returncode == 0
        assert printed_order(result) == "1, 2, 3"

    def test_should_print_every_id_in_lowest_id_order_for_a_fully_disconnected_task_set(self, tmp_path):
        plan = write_plan(tmp_path, "disconnected", task(2, "A task"), task(5, "Another task"), task(9, "Yet another task"))

        result = order(tmp_path, plan, "5, 2, 9")

        assert result.returncode == 0
        assert printed_order(result) == "2, 5, 9"

    def test_should_print_an_order_when_a_joins_second_parent_is_outside_the_requested_set(self, tmp_path):
        plan = write_plan(
            tmp_path, "join-outside-set",
            task(1, "First task"), task(2, "Second task", 1), task(4, "Fourth task", 2, 5), task(5, "Fifth task"),
        )

        result = order(tmp_path, plan, "1, 2, 4")

        assert result.returncode == 0
        assert printed_order(result) == "1, 2, 4"

    def test_should_break_ties_by_lowest_numeric_id_across_multiple_availability_rounds(self, tmp_path):
        plan = write_plan(
            tmp_path, "tie-break",
            task(1, "First task"), task(2, "Second task", 1), task(3, "Third task", 1), task(4, "Fourth task"),
        )

        result = order(tmp_path, plan, "4, 3, 2, 1")

        assert result.returncode == 0
        assert printed_order(result) == "1, 2, 3, 4"

    def test_should_order_a_subset_of_the_plans_task_ids_ignoring_tasks_outside_the_subset(self, tmp_path):
        plan = write_plan(
            tmp_path, "subset",
            task(1, "First task"), task(2, "Second task", 1), task(3, "Third task", 2),
            task(4, "Fourth task", 3), task(5, "Fifth task", 4),
        )

        result = order(tmp_path, plan, "1, 3")

        assert result.returncode == 0
        assert printed_order(result) == "1, 3"

    def test_should_sort_ids_numerically_with_9_before_10_while_reading_both_depends_on_forms(self, tmp_path):
        plan = write_plan(
            tmp_path, "numeric-and-grammar",
            task(9, "Ninth task"), task(10, "Tenth task"), task(11, "Eleventh task", 9),
        )

        result = order(tmp_path, plan, "10, 9, 11")

        assert result.returncode == 0
        assert printed_order(result) == "9, 10, 11"

    def test_should_accept_requested_task_ids_without_spaces_after_the_commas(self, tmp_path):
        plan = write_plan(
            tmp_path, "no-space-commas", task(1, "First task"), task(2, "Second task", 1), task(3, "Third task", 2),
        )

        result = order(tmp_path, plan, "1,2,3")

        assert result.returncode == 0
        assert printed_order(result) == "1, 2, 3"

    def test_should_refuse_to_stack_and_name_both_parents_when_a_task_joins_two_requested_tasks(self, tmp_path):
        plan = write_plan(
            tmp_path, "join",
            task(1, "First task"), task(2, "Second task", 1), task(3, "Third task", 1), task(4, "Fourth task", 2, 3),
        )

        result = order(tmp_path, plan, "1, 2, 3, 4")

        assert result.returncode == 1
        assert "task 4 depends on 2 in-set tasks (2, 3)" in result.stderr


class TestDependsOnGrammar:
    def test_should_accept_a_lone_none_bullet_as_no_dependencies(self, tmp_path):
        plan = write_plan(
            tmp_path, "none-bullet",
            "### 1. First task\n\n**Depends on**:\n- none", task(2, "Second task", 1),
        )

        result = order(tmp_path, plan, "1, 2")

        assert result.returncode == 0
        assert printed_order(result) == "1, 2"

    def test_should_reject_a_none_bullet_mixed_with_task_bullets_with_the_canonical_grammar_error(self, tmp_path):
        plan = write_plan(
            tmp_path, "none-mixed",
            task(1, "First task"), "### 2. Second task\n\n**Depends on**:\n- none\n- Task 1",
        )

        result = support.run_cli(tmp_path, "resolve-task-order.py", plan, "1, 2")

        assert result.returncode == 2
        assert result.stdout == ""
        assert result.stderr.rstrip("\n") == CANONICAL_GRAMMAR_ERROR

    def test_should_stop_with_a_parse_error_when_a_blank_line_separates_depends_on_from_its_bullet(self, tmp_path):
        plan = write_plan(
            tmp_path, "blank-before-bullet",
            "### 1. First task\n\n**Depends on**:\n\n- none", task(2, "Second task", 1),
        )

        result = order(tmp_path, plan, "1, 2")

        assert result.returncode == 2
        assert "unparsable **Depends on** field in: Task 1" in result.stderr


class TestOrderFailures:
    def test_should_fail_with_a_diagnostic_when_the_plan_file_does_not_exist(self, tmp_path):
        result = order(tmp_path, tmp_path / "does-not-exist.md", "1")

        assert result.returncode == 2
        assert result.stderr != ""

    def test_should_fail_with_a_diagnostic_when_called_with_the_wrong_number_of_arguments(self, tmp_path):
        plan = write_plan(tmp_path, "wrong-args", task(1, "First task"))

        result = support.run_cli(tmp_path, "resolve-task-order.py", plan)

        assert result.returncode == 2
        assert result.stderr != ""

    def test_should_fail_naming_a_requested_task_id_missing_from_the_task_breakdown(self, tmp_path):
        plan = write_plan(tmp_path, "unknown-id", task(1, "First task"), task(2, "Second task", 1))

        result = order(tmp_path, plan, "1, 2, 9")

        assert result.returncode == 2
        assert "9" in result.stderr

    def test_should_fail_with_no_order_when_two_requested_tasks_depend_on_each_other(self, tmp_path):
        plan = write_plan(tmp_path, "mutual-cycle", task(1, "First task", 2), task(2, "Second task", 1))

        result = order(tmp_path, plan, "1, 2")

        assert result.returncode == 2
        assert result.stdout == ""
        assert "could not place every requested task" in result.stderr

    def test_should_fail_with_a_diagnostic_when_the_plan_has_no_task_breakdown_section(self, tmp_path):
        plan = tmp_path / "no-breakdown.md"
        plan.write_text("## Some Other Section\n\nnothing relevant here\n", encoding="utf-8")

        result = order(tmp_path, plan, "1")

        assert result.returncode == 2
        assert result.stderr != ""


class TestVerify:
    def test_should_accept_a_valid_reorder_that_is_not_the_lowest_id_order(self, tmp_path):
        plan = write_plan(
            tmp_path, "verify-valid-reorder",
            task(1, "First task"), task(2, "Second task"), task(3, "Third task", 1), task(4, "Fourth task", 1),
        )

        result = verify(tmp_path, plan, "1, 2, 3, 4", "2, 1, 3, 4")

        assert result.returncode == 0
        assert result.stdout == ""

    def test_should_accept_a_pr_subset_reorder_while_other_prs_tasks_sit_outside_the_scope(self, tmp_path):
        plan = write_plan(
            tmp_path, "verify-pr-subset",
            task(1, "First task"), task(2, "Second task"), task(3, "Third task", 1), task(4, "Fourth task", 3),
        )

        result = verify(tmp_path, plan, "1, 2", "2, 1")

        assert result.returncode == 0
        assert result.stdout == ""

    def test_should_reject_and_name_a_task_ordered_before_its_dependency(self, tmp_path):
        plan = write_plan(tmp_path, "verify-single-violation", task(1, "First task"), task(3, "Third task", 1))

        result = verify(tmp_path, plan, "1, 3", "3, 1")

        assert result.returncode == 1
        assert "task 3 is ordered before its dependency task 1" in result.stderr

    def test_should_report_every_task_ordered_before_its_dependency_in_ascending_id_order(self, tmp_path):
        plan = write_plan(
            tmp_path, "verify-multiple-violations",
            task(1, "First task"), task(2, "Second task", 1), task(3, "Third task"), task(4, "Fourth task", 3),
        )

        result = verify(tmp_path, plan, "1, 2, 3, 4", "2, 1, 4, 3")

        assert result.returncode == 1
        first = result.stderr.find("task 2 is ordered before its dependency task 1")
        second = result.stderr.find("task 4 is ordered before its dependency task 3", first + 1)
        assert first != -1 and second != -1

    def test_should_reject_a_task_ordered_before_its_dependency_within_a_pr_subset(self, tmp_path):
        plan = write_plan(
            tmp_path, "verify-subset-violation",
            task(1, "First task"), task(2, "Second task"), task(3, "Third task", 1), task(4, "Fourth task", 3),
        )

        result = verify(tmp_path, plan, "1, 3", "3, 1")

        assert result.returncode == 1
        assert "task 3 is ordered before its dependency task 1" in result.stderr

    def test_should_reject_a_join_and_name_both_parents_whatever_the_candidate_order(self, tmp_path):
        plan = write_plan(
            tmp_path, "verify-join",
            task(1, "First task"), task(2, "Second task", 1), task(3, "Third task", 1), task(4, "Fourth task", 2, 3),
        )

        result = verify(tmp_path, plan, "1, 2, 3, 4", "4, 3, 2, 1")

        assert result.returncode == 1
        assert "task 4 depends on 2 in-set tasks (2, 3)" in result.stderr


class TestVerifyFailures:
    def test_should_fail_naming_a_task_id_found_only_in_the_candidate_order(self, tmp_path):
        plan = write_plan(tmp_path, "verify-unknown-candidate-id", task(1, "First task"), task(2, "Second task", 1))

        result = verify(tmp_path, plan, "1, 2", "1, 9, 2")

        assert result.returncode == 2
        assert "9" in result.stderr

    def test_should_fail_naming_the_id_the_candidate_order_repeats(self, tmp_path):
        plan = write_plan(tmp_path, "verify-duplicate", task(1, "First task"), task(2, "Second task", 1))

        result = verify(tmp_path, plan, "1, 2", "1, 1, 2")

        assert result.returncode == 2
        assert "1" in result.stderr

    def test_should_fail_naming_the_requested_id_the_candidate_order_omits(self, tmp_path):
        plan = write_plan(
            tmp_path, "verify-missing", task(1, "First task"), task(2, "Second task", 1), task(3, "Third task", 2),
        )

        result = verify(tmp_path, plan, "1, 2, 3", "1, 2")

        assert result.returncode == 2
        assert "3" in result.stderr

    def test_should_name_only_the_omitted_requested_id_and_no_task_outside_the_requested_set(self, tmp_path):
        plan = write_plan(
            tmp_path, "verify-scoped-omission",
            task(1, "First task"), task(2, "Second task"), task(3, "Third task", 1), task(4, "Fourth task", 3),
        )

        result = verify(tmp_path, plan, "1, 2", "2")

        assert result.returncode == 2
        assert "1" in result.stderr and "3" not in result.stderr and "4" not in result.stderr

    def test_should_fail_with_a_diagnostic_when_called_with_the_wrong_number_of_arguments(self, tmp_path):
        plan = write_plan(tmp_path, "verify-wrong-args", task(1, "First task"))

        result = support.run_cli(tmp_path, "resolve-task-order.py", "--verify", plan)

        assert result.returncode == 2
        assert result.stderr != ""
