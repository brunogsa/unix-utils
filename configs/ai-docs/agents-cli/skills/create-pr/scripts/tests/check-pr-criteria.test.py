import json
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables


SCRIPT = Path(__file__).resolve().parent.parent / "check-pr-criteria.py"

CRITERIA = {
    "AC-1": "Operator sees the school list sorted by name",
    "AC-2": "Search by school name narrows the list",
    "AC-3": "Search by external id narrows the list",
    "AC-4": "Export downloads the filtered list as CSV",
}


def build_spec(criteria=None):
    criteria = CRITERIA if criteria is None else criteria
    blocks = [f"### {criterion}: {title}\n\n- **Given** a school list\n" for criterion, title in criteria.items()]
    return "# Spec\n\n## Acceptance Criteria\n\n" + "\n".join(blocks)


def build_plan(task_criteria, pr_tasks):
    """task_criteria maps a task number to the criteria its Task
    Details entry declares; pr_tasks maps a PR label to its task
    list, or is the string 'Single PR.'."""
    if isinstance(pr_tasks, str):
        prs = pr_tasks + "\n"
    else:
        prs = "".join(
            f"### {label}. Slice\n\n**Tasks**: {tasks}\n\n**Branch**: `feat/{label.lower()}`\n\n"
            for label, tasks in pr_tasks.items()
        )
    details = "".join(
        f"<details>\n<summary>Task {task} - slice</summary>\n\n"
        "**Testable Acceptance criteria**:\n\n"
        + "".join(f"- {criterion}: covered\n" for criterion in criteria)
        + "\n**Verification**: tests\n\n</details>\n\n"
        for task, criteria in task_criteria.items()
    )
    return (
        "# Plan\n\n## Task Breakdown\n\n"
        + "".join(f"### {task}.\n\n**Brief Description**: slice\n\n" for task in task_criteria)
        + "## PR Breakdown\n\n"
        + prs
        + "\n## Open Questions\n\nnone\n\n# Appendix\n\n## Task Details\n\n"
        + details
    )


STACK_TASKS = {1: ["AC-1"], 2: ["AC-2"], 3: ["AC-3"], 4: ["AC-4"]}
STACK_PRS = {"PR-1": "1", "PR-2": "2, 3", "PR-3": "4"}


@pytest.fixture
def docs(tmp_path):
    def write(spec=None, plan=None):
        spec_path = tmp_path / "spec_schools.md"
        plan_path = tmp_path / "plan_schools.md"
        spec_path.write_text(build_spec() if spec is None else spec, encoding="utf-8")
        plan_path.write_text(build_plan(STACK_TASKS, STACK_PRS) if plan is None else plan, encoding="utf-8")
        return spec_path, plan_path

    return write


def run(*args):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        capture_output=True,
        encoding="utf-8",
        env=with_coverage_collector_variables({"PYTHONUTF8": "1"}),
    )
    return result.returncode, result.stdout, result.stderr


def quoted(criterion):
    return f'"{CRITERIA[criterion]}"'


def build_body(*, evidence, stack="- Posição na pilha: PR 2 de 3, base: `feat/pr-1`\n", out_of_scope=("AC-4",)):
    body = "## Jira link\n\n" + stack + "\n## Evidências\n\n"
    body += "".join(f"- {line}\n" for line in evidence)
    if out_of_scope is not None:
        body += "\n### Fora de escopo\n\n" + "".join(f"- {quoted(c)} (próximo PR)\n" for c in out_of_scope)
    return body + "\n## Appendix - optional reading\n\nnada\n"


PR_2_EVIDENCE = (f"{quoted('AC-2')} - teste automatizado", f"{quoted('AC-3')} - teste automatizado")


@pytest.fixture
def body(tmp_path):
    def write(text):
        path = tmp_path / "pr_schools_pr2.final.md"
        path.write_text(text, encoding="utf-8")
        return path

    return write


class TestList:
    def test_prints_the_criteria_the_prs_tasks_declare_with_their_spec_titles(self, docs):
        spec, plan = docs()

        status, stdout, _ = run("list", spec, plan, "PR-2")

        assert status == 0
        assert json.loads(stdout) == {
            "pr": "PR-2",
            "criteria": [
                {"id": "AC-2", "title": CRITERIA["AC-2"]},
                {"id": "AC-3", "title": CRITERIA["AC-3"]},
            ],
        }

    def test_a_single_pr_plan_assigns_every_spec_criterion_to_pr_1(self, docs):
        spec, plan = docs(plan=build_plan(STACK_TASKS, "Single PR."))

        status, stdout, _ = run("list", spec, plan, "PR-1")

        assert status == 0
        assert [c["id"] for c in json.loads(stdout)["criteria"]] == ["AC-1", "AC-2", "AC-3", "AC-4"]

    def test_fails_naming_a_pr_the_plan_does_not_define(self, docs):
        spec, plan = docs()

        status, stdout, _ = run("list", spec, plan, "PR-9")

        assert status == 1
        assert "PR-9" in stdout


class TestValidate:
    def test_passes_when_every_criterion_sits_in_exactly_one_pr(self, docs):
        spec, plan = docs()

        status, stdout, _ = run("validate", spec, plan)

        assert (status, stdout.startswith("OK:")) == (0, True)

    def test_fails_naming_a_criterion_no_pr_ships(self, docs):
        tasks = {1: ["AC-1"], 2: ["AC-2", "AC-3"]}
        spec, plan = docs(plan=build_plan(tasks, {"PR-1": "1", "PR-2": "2"}))

        status, stdout, _ = run("validate", spec, plan)

        assert status == 1
        assert "FAIL: AC-4 is assigned to no PR" in stdout

    def test_fails_naming_both_prs_when_two_prs_ship_the_same_criterion(self, docs):
        tasks = {1: ["AC-1", "AC-2"], 2: ["AC-2", "AC-3", "AC-4"]}
        spec, plan = docs(plan=build_plan(tasks, {"PR-1": "1", "PR-2": "2"}))

        status, stdout, _ = run("validate", spec, plan)

        assert status == 1
        assert "FAIL: AC-2 is assigned to more than one PR: PR-1, PR-2" in stdout

    def test_fails_naming_a_criterion_the_plan_declares_but_the_spec_lacks(self, docs):
        tasks = {1: ["AC-1", "AC-2"], 2: ["AC-3", "AC-4", "AC-7"]}
        spec, plan = docs(plan=build_plan(tasks, {"PR-1": "1", "PR-2": "2"}))

        status, stdout, _ = run("validate", spec, plan)

        assert status == 1
        assert "FAIL: AC-7 is not defined in the spec" in stdout

    @pytest.mark.parametrize("missing", ["spec", "plan"])
    def test_fails_when_the_spec_or_the_plan_file_is_missing(self, docs, missing):
        spec, plan = docs()
        gone = spec if missing == "spec" else plan
        gone.unlink()

        status, stdout, _ = run("validate", spec, plan)

        assert status == 1
        assert f"FAIL: file not found: {gone}" in stdout


class TestCheckBody:
    def test_passes_a_body_listing_exactly_this_prs_criteria_its_stack_position_and_later_criteria(self, docs, body):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert (status, stdout.startswith("OK:")) == (0, True)

    def test_fails_when_a_criterion_is_listed_by_its_number_only(self, docs, body):
        spec, plan = docs()
        path = body(build_body(evidence=(f"{quoted('AC-2')} - teste", "AC-3 - teste")))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: Evidências does not quote AC-3" in stdout

    def test_fails_when_the_evidence_section_quotes_another_prs_criterion(self, docs, body):
        spec, plan = docs()
        path = body(build_body(evidence=(*PR_2_EVIDENCE, f"{quoted('AC-1')} - teste")))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: Evidências lists AC-1, which belongs to PR-1" in stdout

    def test_fails_when_the_body_has_no_evidence_section(self, docs, body):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE).replace("## Evidências", "## Testes"))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: no Evidências section" in stdout

    def test_fails_when_the_stack_position_block_is_missing(self, docs, body):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE, stack=""))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: no stack-position block (expected 'PR 2 of 3, base: <branch>')" in stdout

    def test_fails_when_the_stack_position_names_another_place_in_the_stack(self, docs, body):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE, stack="- PR 1 of 3, base: `main`\n"))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: no stack-position block (expected 'PR 2 of 3, base: <branch>')" in stdout

    def test_fails_when_the_stack_position_names_no_base_branch(self, docs, body):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE, stack="- PR 2 of 3\n"))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: no stack-position block" in stdout

    def test_fails_when_the_out_of_scope_list_misses_a_later_prs_criterion(self, docs, body):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE, out_of_scope=()))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: out-of-scope list does not quote AC-4 (PR-3)" in stdout

    def test_the_last_pr_needs_no_out_of_scope_list(self, docs, body):
        spec, plan = docs()
        path = body(
            build_body(
                evidence=(f"{quoted('AC-4')} - teste",),
                stack="- PR 3 of 3, base: `feat/pr-2`\n",
                out_of_scope=None,
            )
        )

        status, stdout, _ = run("check-body", path, spec, plan, "PR-3")

        assert (status, stdout.startswith("OK:")) == (0, True)

    def test_a_single_pr_body_needs_no_stack_position_block(self, docs, body):
        spec, plan = docs(plan=build_plan(STACK_TASKS, "Single PR."))
        evidence = tuple(f"{quoted(c)} - teste" for c in CRITERIA)
        path = body(build_body(evidence=evidence, stack="", out_of_scope=None))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-1")

        assert (status, stdout.startswith("OK:")) == (0, True)


@pytest.mark.parametrize(
    "args",
    [(), ("nope",), ("list", "only-spec"), ("validate", "a"), ("check-body", "a", "b", "c")],
)
def test_exits_2_with_usage_on_an_unknown_subcommand_or_wrong_argument_count(args):
    status, _, stderr = run(*args)

    assert status == 2
    assert "usage: check-pr-criteria.py" in stderr
