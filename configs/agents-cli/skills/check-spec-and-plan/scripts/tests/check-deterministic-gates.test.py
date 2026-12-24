"""Blackbox CLI tests for check-deterministic-gates.py.

Every .py gate links to one shared stub, since macOS scans
each newly written executable on its first exec (150 to 450 ms)
while a link to an already-run file costs about 20 ms.

Usage:
  pytest scripts/tests/check-deterministic-gates.test.py
"""

import errno
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RUNNER_SCRIPT = Path(__file__).resolve().parent.parent / "check-deterministic-gates.py"
CLI_SCRIPT = (
    RUNNER_SCRIPT.parent.parent / RUNNER_SCRIPT.name
    if RUNNER_SCRIPT.parent.name == "mutants"
    else RUNNER_SCRIPT
)

SKILL_GATES = (
    "check-mermaid-renders.py",
    "check-sections.py",
    "check-document-links.py",
    "check-test-distribution.py",
    "check-plan-entries.py",
    "check-pr-dag.py",
    "check-tasks-dag.py",
    "check-pr-task-projection.py",
    "check-files-union.py",
    "check-ac-task-consistency.py",
    "check-ac-coverage.py",
    "check-coverage-checklists.py",
    "check-ac-item-coverage.py",
    "check-ac-references.py",
    "check-tac-shape.py",
    "check-section-limits.py",
)
FORMAT_GATES = ("check-density.py", "check-bullet-gap.py", "check-bullet-structure.py", "check-hard-wrap.py")

GATE_STUB = """#!/usr/bin/env bash
name=${0##*/}
echo "$name $*" >> "$CALL_LOG"
{ read -r code; read -r marker; } < "${0%/*}/$name.fixture"
[ -n "$marker" ] && echo "$marker" >&2
exit "$code"
"""

AUTHORING_TEMPLATE_STUB = """#!/usr/bin/env bash
template="$TEMPLATE_FIXTURES/$1-template.md"
if [ ! -f "$template" ]; then
  echo "missing authoring template: $template" >&2
  exit 2
fi
echo "$template"
"""

DOC_FORMAT_STUB = """#!/usr/bin/env bash
rule="$1"
shift
exec "${0%/*}/check-$rule.py" "$@"
"""

PLAN_READER_STUB = """#!/usr/bin/env bash
case "$1" in
  validate-prs) stub=check-pr-dag.py ;;
  validate-tasks) stub=check-tasks-dag.py ;;
  validate-projection) stub=check-pr-task-projection.py ;;
  *) exit 2 ;;
esac
shift
exec "$(dirname "$0")/../skills/check-spec-and-plan/scripts/$stub" "$@"
"""


def write_executable(path, text):
    path.write_text(text)
    path.chmod(0o755)


@pytest.fixture(scope="module")
def gate_stub(tmp_path_factory):
    shared = tmp_path_factory.mktemp("shared")
    stub = shared / "gate-stub"
    write_executable(stub, GATE_STUB)
    (shared / "gate-stub.fixture").write_text("0\n\n")
    subprocess.run([str(stub)], env={"PATH": os.environ["PATH"], "CALL_LOG": os.devnull}, check=True)
    return stub


class Tree:
    def __init__(self, root, gate_stub):
        self.root = root
        self.gate_stub = gate_stub
        self.skills = root / "skills"
        self.sdd = self.skills / "check-spec-and-plan" / "scripts"
        self.shared = root / "scripts"
        self.templates = self.skills / "template-fixtures"
        for directory in (self.sdd, self.shared, self.templates):
            directory.mkdir(parents=True)
        write_executable(self.shared / "get-authoring-template.py", AUTHORING_TEMPLATE_STUB)
        write_executable(self.shared / "check-doc-format.py", DOC_FORMAT_STUB)
        write_executable(self.shared / "read-plan-tasks.py", PLAN_READER_STUB)
        self.runner = self.sdd / CLI_SCRIPT.name
        shutil.copy2(CLI_SCRIPT, self.runner)
        (self.templates / "plan-template.md").write_text("")
        (self.templates / "spec-template.md").write_text("")
        for gate in SKILL_GATES:
            self.stub(self.sdd / gate, 0)
        for gate in FORMAT_GATES:
            self.stub(self.shared / gate, 0)
        self.stub(self.shared / "count-doc-length.py", 0)
        self.call_log = self.skills / "calls.log"
        self.call_log.write_text("")
        self.plan = self.skills / "plan.md"
        self.spec = self.skills / "spec.md"
        self.plan.write_text("")
        self.spec.write_text("")

    def stub(self, path, code, marker=""):
        if not path.is_symlink():
            path.unlink(missing_ok=True)
            path.symlink_to(self.gate_stub)
        Path(f"{path}.fixture").write_text(f"{code}\n{marker}\n")

    def skill_gate(self, name):
        return self.sdd / name

    def format_gate(self, name):
        return self.shared / name

    def run(self, *args):
        env = {
            "PATH": os.environ["PATH"],
            "LC_ALL": "C",
            "HOME": str(self.root / "home"),
            "CALL_LOG": str(self.call_log),
            "TEMPLATE_FIXTURES": str(self.templates),
        }
        return subprocess.run([str(self.runner), *map(str, args)], capture_output=True, text=True, env=env)

    def run_child(self, argv, *, stdout, stderr=None, check):
        assert stdout == subprocess.PIPE
        assert check is False
        executable, *args = argv
        path = Path(executable)
        if path == self.shared / "get-authoring-template.py":
            assert stderr is None
            kind, = args
            assert kind in {"plan", "spec"}
            template = self.templates / f"{kind}-template.md"
            if not template.is_file():
                print(f"missing authoring template: {template}", file=sys.stderr)
                return subprocess.CompletedProcess(argv, 2, b"")
            return subprocess.CompletedProcess(argv, 0, os.fsencode(f"{template}\n"))

        assert stderr == subprocess.STDOUT
        if path == self.shared / "check-doc-format.py":
            rule, *args = args
            assert f"check-{rule}.py" in FORMAT_GATES
            path = self.format_gate(f"check-{rule}.py")
        elif path == self.shared / "read-plan-tasks.py":
            command, *args = args
            gate_name = {
                "validate-prs": "check-pr-dag.py",
                "validate-tasks": "check-tasks-dag.py",
                "validate-projection": "check-pr-task-projection.py",
            }[command]
            path = self.skill_gate(gate_name)
        elif path != self.shared / "count-doc-length.py":
            assert path.parent == self.sdd and path.name in SKILL_GATES
        if not path.is_file():
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), path)
        if not os.access(path, os.X_OK):
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), path)
        with self.call_log.open("a") as log:
            log.write(" ".join([path.name, *args]) + "\n")
        code, marker = Path(f"{path}.fixture").read_text().splitlines()
        return subprocess.CompletedProcess(argv, int(code), os.fsencode(f"{marker}\n") if marker else b"")

    def calls(self):
        return self.call_log.read_text().rstrip("\n")


@pytest.fixture
def tree(tmp_path, gate_stub):
    (tmp_path / "home").mkdir()
    return Tree(tmp_path, gate_stub)


@pytest.fixture
def run_checker(tree, monkeypatch, capfd):
    script_spec = importlib.util.spec_from_file_location("check-deterministic-gates", RUNNER_SCRIPT)
    assert script_spec is not None and script_spec.loader is not None
    checker = importlib.util.module_from_spec(script_spec)
    checker.__file__ = str(tree.runner)
    script_spec.loader.exec_module(checker)
    monkeypatch.setattr(
        checker,
        "subprocess",
        SimpleNamespace(run=tree.run_child, PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT),
    )

    def check(*args):
        arguments = list(map(str, args))
        status = checker.main(arguments)
        stdout, stderr = capfd.readouterr()
        return subprocess.CompletedProcess(arguments, status, stdout, stderr)

    return check


def count_prefix(text, prefix):
    return sum(1 for line in text.split("\n") if line.startswith(prefix))


def test_should_run_every_member_in_the_reference_order_and_pass_when_given_a_plan_and_a_spec(tree, run_checker):
    result = run_checker(tree.plan, tree.spec)
    assert result.returncode == 0
    plan, spec, templates = tree.plan, tree.spec, tree.templates
    assert tree.calls() == "\n".join(
        [
            f"check-mermaid-renders.py {plan}",
            f"check-mermaid-renders.py {spec}",
            *(f"{gate} {plan}" for gate in FORMAT_GATES),
            *(f"{gate} {spec}" for gate in FORMAT_GATES),
            f"check-sections.py {plan} {templates}/plan-template.md",
            f"check-sections.py {spec} {templates}/spec-template.md",
            f"check-document-links.py {plan}",
            f"check-document-links.py {spec}",
            f"check-test-distribution.py {plan}",
            f"check-plan-entries.py {plan}",
            f"check-pr-dag.py {plan}",
            f"check-tasks-dag.py {plan}",
            f"check-pr-task-projection.py {plan}",
            f"check-files-union.py {plan}",
            f"check-ac-task-consistency.py {plan}",
            f"check-ac-coverage.py {plan} {spec}",
            f"check-coverage-checklists.py {spec}",
            f"check-ac-item-coverage.py {plan}",
            f"check-ac-item-coverage.py {spec}",
            f"check-ac-references.py {plan}",
            f"check-ac-references.py {spec}",
            f"check-tac-shape.py {plan}",
            f"check-tac-shape.py {spec}",
            f"check-section-limits.py {plan}",
            f"check-section-limits.py {spec}",
            f"count-doc-length.py {plan}",
            f"count-doc-length.py {spec}",
        ]
    )
    assert count_prefix(result.stdout, "PASS ") == 33
    assert "PASS exit=0 check-ac-coverage.py (plan+spec)" in result.stdout.splitlines()


@pytest.mark.parametrize("document", ["spec", "plan"])
def test_a_local_link_blocks_the_supplied_document_even_without_its_companion(tree, run_checker, document):
    tree.stub(tree.skill_gate("check-document-links.py"), 1, "local link to notes.md")
    args = ["--spec-only", tree.spec] if document == "spec" else [tree.plan]

    result = run_checker(*args)

    assert result.returncode == 1
    assert f"FAIL exit=1 check-document-links.py ({document})" in result.stdout
    assert "local link to notes.md" in result.stdout


def test_should_run_and_report_the_criterion_shape_gate_for_each_supplied_document(tree, run_checker):
    plan_result = run_checker(tree.plan)
    plan_calls = tree.calls().split("\n")
    tree.call_log.write_text("")
    spec_result = run_checker("--spec-only", tree.spec)
    spec_calls = tree.calls().split("\n")

    assert (plan_result.returncode, spec_result.returncode) == (0, 0)
    assert [call for call in plan_calls if "check-tac-shape.py" in call] == [f"check-tac-shape.py {tree.plan}"]
    assert [call for call in spec_calls if "check-tac-shape.py" in call] == [f"check-tac-shape.py {tree.spec}"]
    assert "PASS exit=0 check-tac-shape.py (plan)" in plan_result.stdout.splitlines()
    assert "SKIP exit=- check-tac-shape.py (spec)" in plan_result.stdout.splitlines()
    assert "SKIP exit=- check-tac-shape.py (plan)" in spec_result.stdout.splitlines()
    assert "PASS exit=0 check-tac-shape.py (spec)" in spec_result.stdout.splitlines()


def test_runs_the_section_limits_gate_on_a_spec_and_on_a_plan(tree, run_checker):
    both_result = run_checker(tree.plan, tree.spec)
    both_calls = tree.calls().split("\n")
    tree.call_log.write_text("")
    spec_result = run_checker("--spec-only", tree.spec)
    spec_calls = tree.calls().split("\n")

    assert (both_result.returncode, spec_result.returncode) == (0, 0)
    assert [call for call in both_calls if "check-section-limits.py" in call] == [
        f"check-section-limits.py {tree.plan}",
        f"check-section-limits.py {tree.spec}",
    ]
    assert [call for call in spec_calls if "check-section-limits.py" in call] == [
        f"check-section-limits.py {tree.spec}"
    ]
    assert "PASS exit=0 check-section-limits.py (plan)" in both_result.stdout
    assert "PASS exit=0 check-section-limits.py (spec)" in both_result.stdout.splitlines()
    assert "SKIP exit=- check-section-limits.py (plan)" in spec_result.stdout
    assert "PASS exit=0 check-section-limits.py (spec)" in spec_result.stdout.splitlines()


def test_reports_both_sizes_for_each_document_and_fails_the_oversized_one(tree):
    counter = tree.shared / "count-doc-length.py"
    counter.unlink()
    counter.symlink_to(CLI_SCRIPT.parents[3] / "scripts" / counter.name)
    tree.plan.write_text("word " * 3001)
    tree.spec.write_text("Intro\n# Appendix\nNotes")

    result = tree.run(tree.plan, tree.spec)

    assert result.returncode == 1
    assert "FAIL exit=2 count-doc-length.py (plan)" in result.stdout
    assert "OVER core: 3001 words" in result.stdout
    assert "PASS exit=0 count-doc-length.py (spec)" in result.stdout
    assert "core words: 1\n" in result.stdout
    assert "total words: 4\n" in result.stdout


@pytest.mark.parametrize("document", ["spec", "plan"])
def test_length_blocks_either_document_alone(tree, run_checker, document):
    tree.stub(tree.shared / "count-doc-length.py", 2, "OVER total: 8001 words")
    args = ["--spec-only", tree.spec] if document == "spec" else [tree.plan]

    result = run_checker(*args)

    assert result.returncode == 1
    assert f"FAIL exit=2 count-doc-length.py ({document})" in result.stdout
    assert "OVER total: 8001 words" in result.stdout


def test_runs_no_per_criterion_verification_table_gate_when_a_spec_is_passed(tree):
    result = tree.run(tree.plan, tree.spec)

    assert result.returncode == 0
    assert "verification" not in (result.stdout + result.stderr).lower()
    assert "verification" not in tree.calls().lower()


def test_should_skip_the_spec_taking_gates_and_report_them_as_skipped_when_given_no_spec(tree, run_checker):
    result = run_checker(tree.plan)
    assert result.returncode == 0
    calls = tree.calls()
    assert "spec.md" not in calls
    assert "check-coverage-checklists.py" not in calls
    assert "SKIP exit=- check-coverage-checklists.py" in result.stdout
    assert "PASS exit=0 check-coverage-checklists.py" not in result.stdout
    assert count_prefix(result.stdout, "SKIP ") == 13


def test_runs_the_coverage_gate_on_a_plan_with_no_spec(tree, run_checker):
    result = run_checker(tree.plan)

    assert result.returncode == 0
    assert f"check-ac-coverage.py {tree.plan}" in tree.calls().split("\n")
    assert "PASS exit=0 check-ac-coverage.py (plan)" in result.stdout.splitlines()
    assert "SKIP exit=- check-ac-coverage.py" not in result.stdout


def test_should_block_a_standalone_plan_when_its_acceptance_criterion_groups_are_invalid(tree, run_checker):
    valid = run_checker(tree.plan)
    assert valid.returncode == 0
    assert f"check-ac-item-coverage.py {tree.plan}" in tree.calls().splitlines()
    tree.stub(tree.skill_gate("check-ac-item-coverage.py"), 1, "missing Happy Path")

    invalid = run_checker(tree.plan)

    assert invalid.returncode == 1
    assert "FAIL exit=1 check-ac-item-coverage.py (plan)" in invalid.stdout
    assert "missing Happy Path" in invalid.stdout


def test_should_keep_running_after_a_failing_gate_show_its_output_and_exit_non_zero(tree, run_checker):
    tree.stub(tree.skill_gate("check-sections.py"), 1, "MISSING-SECTION-MARKER")
    result = run_checker(tree.plan, tree.spec)
    assert result.returncode == 1
    assert "FAIL exit=1 check-sections.py" in result.stdout
    assert "MISSING-SECTION-MARKER" in result.stdout + result.stderr
    assert f"check-coverage-checklists.py {tree.spec}" in tree.calls()


def test_should_report_an_unrunnable_gate_as_a_failure_and_keep_running(tree, run_checker):
    gate = tree.skill_gate("check-sections.py")
    gate.unlink()
    gate.write_text("")
    result = run_checker(tree.plan, tree.spec)
    assert result.returncode == 1
    assert "FAIL exit=126 check-sections.py (plan)" in result.stdout
    assert f"check-coverage-checklists.py {tree.spec}" in tree.calls()


def test_should_report_a_missing_gate_as_a_failure_and_keep_running(tree, run_checker):
    tree.skill_gate("check-sections.py").unlink()
    result = run_checker(tree.plan, tree.spec)
    assert result.returncode == 1
    assert "FAIL exit=127 check-sections.py (plan)" in result.stdout
    assert f"check-coverage-checklists.py {tree.spec}" in tree.calls()


def test_should_stay_quiet_about_a_passing_gate_output(tree, run_checker):
    tree.stub(tree.skill_gate("check-pr-dag.py"), 0, "PASSING-CHATTER")
    result = run_checker(tree.plan, tree.spec)
    assert "PASSING-CHATTER" not in result.stdout + result.stderr


def test_should_count_a_gate_usage_error_as_a_failure(tree, run_checker):
    tree.stub(tree.skill_gate("check-tasks-dag.py"), 2, "USAGE-MARKER")
    result = run_checker(tree.plan, tree.spec)
    assert result.returncode == 1
    assert "FAIL exit=2 check-tasks-dag.py" in result.stdout


def test_should_warn_without_failing_the_run_when_a_density_check_finds_a_violation(tree, run_checker):
    tree.stub(tree.format_gate("check-density.py"), 1, "TOO-DENSE-MARKER")
    result = run_checker(tree.plan, tree.spec)
    assert result.returncode == 0
    assert "WARN exit=1 check-density.py" in result.stdout
    assert "TOO-DENSE-MARKER" in result.stdout + result.stderr


def test_should_warn_without_failing_the_run_when_a_plan_or_spec_has_a_hard_wrapped_paragraph(tree, run_checker):
    tree.stub(tree.format_gate("check-hard-wrap.py"), 1, "HARD-WRAP-MARKER")
    result = run_checker(tree.plan, tree.spec)
    assert result.returncode == 0
    assert "WARN exit=1 check-hard-wrap.py (plan)" in result.stdout
    assert "WARN exit=1 check-hard-wrap.py (spec)" in result.stdout
    assert "HARD-WRAP-MARKER" in result.stdout + result.stderr


def test_should_count_a_hard_wrap_checker_usage_error_as_a_failure(tree, run_checker):
    tree.stub(tree.format_gate("check-hard-wrap.py"), 2, "UNREADABLE-MARKER")
    result = run_checker(tree.plan, tree.spec)
    assert result.returncode == 1
    assert "FAIL exit=2 check-hard-wrap.py (plan)" in result.stdout


def test_should_exit_2_with_usage_on_stderr_when_given_no_arguments(run_checker):
    result = run_checker()
    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_should_exit_2_with_usage_on_stderr_when_given_more_than_two_arguments(tree, run_checker):
    result = run_checker(tree.plan, tree.spec, tree.plan)
    assert result.returncode == 2
    assert "usage:" in result.stderr


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_should_print_usage_on_stdout_and_exit_0_without_running_any_gate_when_given_help_or_h(tree, run_checker, flag):
    result = run_checker(flag)
    assert result.returncode == 0
    assert "usage:" in result.stdout
    assert result.stderr == ""
    assert tree.calls() == ""


def test_should_exit_2_naming_the_option_with_usage_on_stderr_when_given_an_unknown_option(tree, run_checker):
    result = run_checker("--bogus", tree.plan)
    assert result.returncode == 2
    assert "error: unknown option: --bogus" in result.stderr
    assert "usage:" in result.stderr
    assert tree.calls() == ""


def test_should_run_exactly_the_spec_gates_and_report_the_plan_gates_as_skipped_when_given_spec_only(tree, run_checker):
    result = run_checker("--spec-only", tree.spec)
    assert result.returncode == 0
    spec = tree.spec
    assert tree.calls() == "\n".join(
        [
            f"check-mermaid-renders.py {spec}",
            *(f"{gate} {spec}" for gate in FORMAT_GATES),
            f"check-sections.py {spec} {tree.templates}/spec-template.md",
            f"check-document-links.py {spec}",
            f"check-coverage-checklists.py {spec}",
            f"check-ac-item-coverage.py {spec}",
            f"check-ac-references.py {spec}",
            f"check-tac-shape.py {spec}",
            f"check-section-limits.py {spec}",
            f"count-doc-length.py {spec}",
        ]
    )
    assert "plan-template.md" not in tree.calls()
    assert "SKIP exit=- check-test-distribution.py" in result.stdout
    assert "SKIP exit=- check-ac-coverage.py" in result.stdout
    assert "PASS exit=0 check-pr-dag.py" not in result.stdout


def test_should_exit_1_with_the_failing_gate_when_a_spec_gate_fails_in_spec_only_mode(tree, run_checker):
    tree.stub(tree.skill_gate("check-sections.py"), 1, "MISSING-SECTION-MARKER")
    result = run_checker("--spec-only", tree.spec)
    assert result.returncode == 1
    assert "FAIL exit=1 check-sections.py (spec)" in result.stdout


def test_should_exit_2_with_usage_on_stderr_when_spec_only_has_no_file_argument(tree, run_checker):
    result = run_checker("--spec-only")
    assert result.returncode == 2
    assert "usage:" in result.stderr
    assert tree.calls() == ""


def test_should_exit_2_naming_the_file_when_the_spec_only_file_is_missing(tree, run_checker):
    result = run_checker("--spec-only", tree.skills / "nospec.md")
    assert result.returncode == 2
    assert "nospec.md" in result.stderr
    assert tree.calls() == ""


def test_should_exit_2_naming_the_file_when_the_plan_is_missing(tree, run_checker):
    result = run_checker(tree.skills / "nope.md")
    assert result.returncode == 2
    assert "nope.md" in result.stderr
    assert tree.calls() == ""


def test_should_exit_2_naming_the_file_when_the_spec_is_missing(tree, run_checker):
    result = run_checker(tree.plan, tree.skills / "nospec.md")
    assert result.returncode == 2
    assert "nospec.md" in result.stderr


def test_should_exit_2_naming_the_directory_when_the_doc_standards_sibling_is_missing(tree):
    (tree.shared / "check-doc-format.py").unlink()
    result = tree.run(tree.plan, tree.spec)
    assert result.returncode == 2
    assert "error: cannot execute document format checker" in result.stderr
    assert tree.calls() == ""


def test_should_exit_2_naming_the_directory_when_the_assets_sibling_is_missing(tree, run_checker):
    shutil.rmtree(tree.templates)
    result = run_checker(tree.plan, tree.spec)
    assert result.returncode == 2
    assert "missing authoring template" in result.stderr
    assert tree.calls() == ""
