import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parent.parent / "check-pr-criteria.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT
SCRIPT_SPEC = importlib.util.spec_from_file_location("check-pr-criteria", SCRIPT)
if SCRIPT_SPEC is None or SCRIPT_SPEC.loader is None:
    raise ImportError(f"cannot load {SCRIPT}")
CHECK_PR_CRITERIA = importlib.util.module_from_spec(SCRIPT_SPEC)
CHECK_PR_CRITERIA.__file__ = str(CLI_SCRIPT)
SCRIPT_SPEC.loader.exec_module(CHECK_PR_CRITERIA)

CRITERIA = {
    "UTAC-1": "Operator sees the school list sorted by name",
    "UTAC-2": "Search by school name narrows the list",
    "UTAC-3": "Search by external id narrows the list",
    "UTAC-4": "Export downloads the filtered list as CSV",
}


def build_spec(criteria=None):
    criteria = CRITERIA if criteria is None else criteria
    blocks = [f"### {criterion}: {title}\n\n- **Given** a school list\n" for criterion, title in criteria.items()]
    return "# Spec\n\n## Acceptance Criteria\n\n" + "\n".join(blocks)


def build_plan(task_criteria, pr_tasks, plan_criteria=None):
    """task_criteria maps a task number to the criteria its Task
    Breakdown entry in the appendix declares; pr_tasks maps a PR
    label to its task list, or is the string 'Single PR.';
    plan_criteria maps a criterion id to its title for the
    plan's own Testable Acceptance Criteria section."""
    criteria_section = ""
    if plan_criteria:
        criteria_section = "## Testable Acceptance Criteria\n\n" + "".join(
            f"### {criterion}: {title}\n\n- **Given** a school list\n\n" for criterion, title in plan_criteria.items()
        )
    if isinstance(pr_tasks, str):
        prs = pr_tasks + "\n"
    else:
        prs = "".join(
            f"### {label}. Slice\n\n**Tasks**: "
            + ", ".join(f"[Task {number.strip()}]" for number in tasks.split(","))
            + f"\n\n**Branch**: `feat/{label.lower()}`\n\n"
            for label, tasks in pr_tasks.items()
        )
    entries = "".join(
        f"### {task}. Slice\n\n**Brief Description**: slice\n\n"
        "**Testable Acceptance criteria**:\n"
        + "".join(f"- Covers {criterion} through the 1 test tagged T{task}.\n" for criterion in criteria)
        + "\n**Verification**: tests\n\n"
        for task, criteria in task_criteria.items()
    )
    return (
        "# Plan\n\n"
        + criteria_section
        + "## PR Breakdown\n\n"
        + prs
        + "\n## Open Questions\n\nnone\n\n# Appendix\n\n## Task Breakdown\n\n"
        + entries
    )


STACK_TASKS = {1: ["UTAC-1"], 2: ["UTAC-2"], 3: ["UTAC-3"], 4: ["UTAC-4"]}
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


@pytest.fixture
def run(capsys):
    def check(*args):
        status = CHECK_PR_CRITERIA.main(list(map(str, args)))
        stdout, stderr = capsys.readouterr()
        return status, stdout, stderr

    return check


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_describes_the_three_commands_without_input_files(run, flag):
    status, stdout, stderr = run(flag)

    assert status == 0
    assert "list        prints the PR's criteria as JSON" in stdout
    assert "validate    every spec and plan criterion sits in exactly one PR" in stdout
    assert "check-body  the body's `## Evidências` section" in stdout
    assert stderr == ""


def quoted(criterion):
    return f'"{CRITERIA[criterion]}"'


def build_body(*, evidence, stack="- Posição na pilha: PR 2 de 3, base: `feat/pr-1`\n", out_of_scope=("UTAC-4",)):
    body = "## Jira link\n\n" + stack + "\n## Evidências\n\n"
    body += "".join(f"- {line}\n" for line in evidence)
    if out_of_scope is not None:
        body += "\n### Fora de escopo\n\n" + "".join(f"- {quoted(c)} (próximo PR)\n" for c in out_of_scope)
    return body + "\n## Appendix - optional reading\n\nnada\n"


PR_2_EVIDENCE = (f"{quoted('UTAC-2')} - teste automatizado", f"{quoted('UTAC-3')} - teste automatizado")


@pytest.fixture
def body(tmp_path):
    def write(text):
        path = tmp_path / "pr_schools_pr2.final.md"
        path.write_text(text, encoding="utf-8")
        return path

    return write


class TestList:
    def test_prints_the_criteria_the_prs_tasks_declare_with_their_spec_titles(self, docs, run):
        spec, plan = docs()

        status, stdout, _ = run("list", spec, plan, "PR-2")

        assert status == 0
        assert json.loads(stdout) == {
            "pr": "PR-2",
            "criteria": [
                {"id": "UTAC-2", "title": CRITERIA["UTAC-2"]},
                {"id": "UTAC-3", "title": CRITERIA["UTAC-3"]},
            ],
        }

    def test_a_single_pr_plan_assigns_every_spec_criterion_to_pr_1(self, docs, run):
        spec, plan = docs(plan=build_plan(STACK_TASKS, "Single PR."))

        status, stdout, _ = run("list", spec, plan, "PR-1")

        assert status == 0
        assert [c["id"] for c in json.loads(stdout)["criteria"]] == ["UTAC-1", "UTAC-2", "UTAC-3", "UTAC-4"]

    def test_fails_naming_a_pr_the_plan_does_not_define(self, docs, run):
        spec, plan = docs()

        status, stdout, _ = run("list", spec, plan, "PR-9")

        assert status == 1
        assert "PR-9" in stdout


DELIVERY_TITLE = "Each PR reader maps the delivery ids"
DELIVERY_PLAN_CRITERIA = {"DTAC-1": DELIVERY_TITLE}
MIXED_TASKS = {1: ["UTAC-1"], 2: ["UTAC-2", "DTAC-1"]}
MIXED_PRS = {"PR-1": "1", "PR-2": "2"}


class TestListUserAndDeliveryCriteria:
    def test_maps_each_pr_to_criteria_read_from_the_appendix_task_breakdown_entries(self, docs, run):
        spec, plan = docs()

        status, stdout, _ = run("list", spec, plan, "PR-3")

        assert status == 0
        assert [c["id"] for c in json.loads(stdout)["criteria"]] == ["UTAC-4"]


    def test_maps_each_pr_to_the_user_and_delivery_criteria_its_tasks_declare(self, docs, run):
        plan = build_plan(MIXED_TASKS, MIXED_PRS, DELIVERY_PLAN_CRITERIA)
        spec, plan_path = docs(plan=plan)

        status, stdout, _ = run("list", spec, plan_path, "PR-2")

        assert status == 0
        assert [c["id"] for c in json.loads(stdout)["criteria"]] == ["UTAC-2", "DTAC-1"]

    def test_takes_a_delivery_criterions_title_from_the_plan(self, docs, run):
        plan = build_plan(MIXED_TASKS, MIXED_PRS, DELIVERY_PLAN_CRITERIA)
        spec, plan_path = docs(plan=plan)

        status, stdout, _ = run("list", spec, plan_path, "PR-2")

        assert status == 0
        assert json.loads(stdout)["criteria"][1] == {"id": "DTAC-1", "title": DELIVERY_TITLE}

    def test_lists_a_plan_only_plans_pr_criteria_with_no_spec_argument(self, docs, run):
        plan = build_plan(MIXED_TASKS, MIXED_PRS, {**CRITERIA, **DELIVERY_PLAN_CRITERIA})
        _, plan_path = docs(plan=plan)

        status, stdout, _ = run("list", plan_path, "PR-2")

        assert status == 0
        assert json.loads(stdout) == {
            "pr": "PR-2",
            "criteria": [
                {"id": "UTAC-2", "title": CRITERIA["UTAC-2"]},
                {"id": "DTAC-1", "title": DELIVERY_TITLE},
            ],
        }

    def test_fails_naming_the_rename_script_when_the_spec_holds_a_legacy_acceptance_criterion_heading(self, docs, run):
        legacy = "A" + "C"
        spec, plan = docs(spec=build_spec({f"{legacy}-1": CRITERIA["UTAC-1"]}))

        status, stdout, _ = run("list", spec, plan, "PR-1")

        assert status == 1
        assert f"FAIL: {spec}:5: legacy acceptance-criterion heading" in stdout
        assert f"rename-criterion-ids.py --write {spec}" in stdout


class TestValidate:
    def test_passes_when_every_criterion_sits_in_exactly_one_pr(self, docs, run):
        spec, plan = docs()

        status, stdout, _ = run("validate", spec, plan)

        assert (status, stdout.startswith("OK:")) == (0, True)

    def test_fails_naming_a_criterion_no_pr_ships(self, docs, run):
        tasks = {1: ["UTAC-1"], 2: ["UTAC-2", "UTAC-3"]}
        spec, plan = docs(plan=build_plan(tasks, {"PR-1": "1", "PR-2": "2"}))

        status, stdout, _ = run("validate", spec, plan)

        assert status == 1
        assert "FAIL: UTAC-4 is assigned to no PR" in stdout

    def test_fails_naming_both_prs_when_two_prs_ship_the_same_criterion(self, docs, run):
        tasks = {1: ["UTAC-1", "UTAC-2"], 2: ["UTAC-2", "UTAC-3", "UTAC-4"]}
        spec, plan = docs(plan=build_plan(tasks, {"PR-1": "1", "PR-2": "2"}))

        status, stdout, _ = run("validate", spec, plan)

        assert status == 1
        assert "FAIL: UTAC-2 is assigned to more than one PR: PR-1, PR-2" in stdout

    def test_fails_naming_a_criterion_the_plan_declares_but_the_spec_lacks(self, docs, run):
        tasks = {1: ["UTAC-1", "UTAC-2"], 2: ["UTAC-3", "UTAC-4", "UTAC-7"]}
        spec, plan = docs(plan=build_plan(tasks, {"PR-1": "1", "PR-2": "2"}))

        status, stdout, _ = run("validate", spec, plan)

        assert status == 1
        assert "FAIL: UTAC-7 is not defined in the spec" in stdout

    @pytest.mark.parametrize("missing", ["spec", "plan"])
    def test_fails_when_the_spec_or_the_plan_file_is_missing(self, docs, missing, run):
        spec, plan = docs()
        gone = spec if missing == "spec" else plan
        gone.unlink()

        status, stdout, _ = run("validate", spec, plan)

        assert status == 1
        assert f"FAIL: file not found: {gone}" in stdout


class TestCheckBody:
    def test_passes_a_body_listing_exactly_this_prs_criteria_its_stack_position_and_later_criteria(self, docs, body, run):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert (status, stdout.startswith("OK:")) == (0, True)

    def test_fails_when_a_criterion_is_listed_by_its_number_only(self, docs, body, run):
        spec, plan = docs()
        path = body(build_body(evidence=(f"{quoted('UTAC-2')} - teste", "UTAC-3 - teste")))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: Evidências does not quote UTAC-3" in stdout

    def test_fails_when_the_evidence_section_quotes_another_prs_criterion(self, docs, body, run):
        spec, plan = docs()
        path = body(build_body(evidence=(*PR_2_EVIDENCE, f"{quoted('UTAC-1')} - teste")))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: Evidências lists UTAC-1, which belongs to PR-1" in stdout

    def test_fails_when_the_body_has_no_evidence_section(self, docs, body, run):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE).replace("## Evidências", "## Testes"))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: no Evidências section" in stdout

    def test_fails_when_the_stack_position_block_is_missing(self, docs, body, run):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE, stack=""))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: no stack-position block (expected 'PR 2 of 3, base: <branch>')" in stdout

    def test_fails_when_the_stack_position_names_another_place_in_the_stack(self, docs, body, run):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE, stack="- PR 1 of 3, base: `main`\n"))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: no stack-position block (expected 'PR 2 of 3, base: <branch>')" in stdout

    def test_fails_when_the_stack_position_names_no_base_branch(self, docs, body, run):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE, stack="- PR 2 of 3\n"))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: no stack-position block" in stdout

    def test_fails_when_the_out_of_scope_list_misses_a_later_prs_criterion(self, docs, body, run):
        spec, plan = docs()
        path = body(build_body(evidence=PR_2_EVIDENCE, out_of_scope=()))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-2")

        assert status == 1
        assert "FAIL: out-of-scope list does not quote UTAC-4 (PR-3)" in stdout

    def test_the_last_pr_needs_no_out_of_scope_list(self, docs, body, run):
        spec, plan = docs()
        path = body(
            build_body(
                evidence=(f"{quoted('UTAC-4')} - teste",),
                stack="- PR 3 of 3, base: `feat/pr-2`\n",
                out_of_scope=None,
            )
        )

        status, stdout, _ = run("check-body", path, spec, plan, "PR-3")

        assert (status, stdout.startswith("OK:")) == (0, True)

    def test_a_single_pr_body_needs_no_stack_position_block(self, docs, body, run):
        spec, plan = docs(plan=build_plan(STACK_TASKS, "Single PR."))
        evidence = tuple(f"{quoted(c)} - teste" for c in CRITERIA)
        path = body(build_body(evidence=evidence, stack="", out_of_scope=None))

        status, stdout, _ = run("check-body", path, spec, plan, "PR-1")

        assert (status, stdout.startswith("OK:")) == (0, True)


@pytest.mark.parametrize(
    "args",
    [("nope",), ("list", "only-plan"), ("validate",), ("check-body", "a", "b")],
)
def test_exits_2_with_usage_on_an_unknown_subcommand_or_wrong_argument_count(args, run):
    status, _, stderr = run(*args)

    assert status == 2
    assert "usage: check-pr-criteria.py" in stderr


def test_cli_exits_2_with_usage_when_no_subcommand_is_given(child_process_env):
    result = subprocess.run(
        [sys.executable, str(CLI_SCRIPT)],
        capture_output=True,
        encoding="utf-8",
        env=child_process_env({"PYTHONUTF8": "1"}),
    )

    assert result.returncode == 2
    assert "usage: check-pr-criteria.py" in result.stderr
