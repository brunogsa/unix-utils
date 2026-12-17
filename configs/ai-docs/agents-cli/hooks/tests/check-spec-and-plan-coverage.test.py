import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
GATE = HOOKS_DIR / "check-spec-and-plan-coverage.py"
BLOCKED = 2
RECONCILE_RULES = (
    "How to reconcile (each criterion's Automated tests tree is the source of truth for test titles):\n"
    "- Twin - a FAIL line that is a clear rename/typo/whitespace variant of a real title on the "
    "other side: align the other side to the Automated tests tree title. Only if the tree is "
    "itself the lone dissenter is the typo there.\n"
    "- Genuine gap - a test that exists nowhere, a missing criterion heading, a tree leaf tagged "
    "with no task: INTERVIEW the user before editing; it needs the plan author's intent.\n"
    "- NEVER delete a planned test, invent an Automated tests leaf, or fabricate a criterion "
    "heading/citation to force the gates green. Residual drift is fine - one honest pass, no looping (this handoff "
    "won't re-block).\n"
    "\n"
    "Re-run to confirm: ~/unix-utils/configs/ai-docs/agents-cli/scripts/check-spec-and-plan.py coverage <plan> [<spec>]."
)


@pytest.fixture
def workspace(tmp_path):
    """A copy of the hooks beside an empty scripts directory,
    the checkout layout the gate resolves its checker through.
    HOME is the workspace and holds no .claude install."""
    hooks = tmp_path / "agents-cli" / "hooks"
    hooks.mkdir(parents=True)
    (tmp_path / "agents-cli" / "scripts").mkdir()
    shutil.copy2(GATE, hooks / GATE.name)
    (hooks / "lib").symlink_to(HOOKS_DIR / "lib")
    return tmp_path


def hook_copy(workspace, name):
    return workspace / "agents-cli" / "hooks" / name


def write_checker(path, body, executable=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755 if executable else 0o644)
    return path


def install_checker(workspace, body, executable=True):
    return write_checker(workspace / "agents-cli" / "scripts" / "check-spec-and-plan.py", body, executable)


def write_doc(workspace, name, text):
    (workspace / name).write_text(text, encoding="utf-8")


@pytest.fixture
def run_gate(child_process_env):
    def run(workspace, stdin="{}", argv=None):
        return subprocess.run(
            argv or [sys.executable, str(hook_copy(workspace, GATE.name))],
            check=False, cwd=workspace, input=stdin, capture_output=True, text=True, timeout=30,
            env=child_process_env({"PATH": os.environ["PATH"], "HOME": str(workspace), "LANG": "C.UTF-8"}),
        )

    return run


@pytest.fixture
def gate_module(workspace, monkeypatch):
    monkeypatch.syspath_prepend(str(HOOKS_DIR))
    monkeypatch.chdir(workspace)
    spec = importlib.util.spec_from_file_location("check-spec-and-plan-coverage", GATE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "__file__", str(hook_copy(workspace, GATE.name)))
    return module


@pytest.fixture
def run_gate_in_process(gate_module, capsys):
    def run(stdin="{}"):
        code = gate_module.main([], stdin=io.BytesIO(stdin.encode()))
        output = capsys.readouterr()
        return subprocess.CompletedProcess([], code, output.out, output.err)

    return run


@pytest.fixture
def checker_calls(gate_module, workspace, monkeypatch):
    def record(diagnostics=b"Missing planned test\n", status=1):
        checker = install_checker(workspace, "exit 99\n")
        calls = []

        def run(argv, *, stdout, stderr, check):
            assert argv[0] == str(checker)
            assert (stdout, stderr, check) == (subprocess.PIPE, subprocess.STDOUT, False)
            calls.append(argv[1:])
            return subprocess.CompletedProcess(argv, status, diagnostics)

        checker_process = SimpleNamespace(run=run, PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT)
        monkeypatch.setattr(gate_module, "subprocess", checker_process)
        return calls

    return record


def reason_of(result):
    decision = json.loads(result.stdout)
    assert decision["decision"] == "block"
    return decision["reason"]


def assert_silent(result):
    assert (result.returncode, result.stdout) == (0, ""), result.stderr


class TestCoverageDriftBlock:
    def test_passes_the_spec_to_the_coverage_check_when_its_criteria_open_with_user_criterion_headings(
        self, workspace, run_gate_in_process, checker_calls,
    ):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        write_doc(workspace, "spec_sample.md", "### UTAC-1: proof\n")
        calls = checker_calls()

        assert "Missing planned test" in reason_of(run_gate_in_process())
        assert calls == [["coverage", "plan_sample.md", "spec_sample.md"]]

    @pytest.mark.parametrize("spec_text", [
        "# Spec\n",
        "### " + "A" + "C-1: proof\n",
        "### DTAC-1: proof\n",
    ], ids=["no criterion heading", "legacy acceptance-criterion heading", "delivery criterion heading"])
    def test_passes_the_spec_to_the_coverage_check_whatever_its_criterion_headings(
        self, workspace, run_gate_in_process, checker_calls, spec_text,
    ):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        write_doc(workspace, "spec_sample.md", spec_text)
        calls = checker_calls()

        assert "Missing planned test" in reason_of(run_gate_in_process())
        assert calls == [["coverage", "plan_sample.md", "spec_sample.md"]]

    def test_passes_only_the_plan_when_no_spec_sits_beside_it(self, workspace, run_gate_in_process, checker_calls):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        calls = checker_calls()

        assert "Missing planned test" in reason_of(run_gate_in_process())
        assert calls == [["coverage", "plan_sample.md"]]

    def test_blocks_with_the_itemized_drift_and_the_reconcile_rules(self, workspace, run_gate_in_process):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        install_checker(workspace, "echo 'FAIL: criterion two cites no test' >&2\necho >&2\necho 'FAIL: T3 in no task'\nexit 1\n")

        reason = reason_of(run_gate_in_process())

        assert reason == (
            "Spec-driven coverage drift in CWD spec/plan docs - reconcile it, then re-run the gates to confirm:\n"
            "\n"
            "- plan_sample.md:\nFAIL: criterion two cites no test\nFAIL: T3 in no task\n"
            "\n" + RECONCILE_RULES
        )

    def test_itemizes_each_drifting_plan_in_name_order_and_skips_a_clean_one(self, workspace, run_gate_in_process):
        for slug in ("zeta", "alpha", "mid"):
            write_doc(workspace, f"plan_{slug}.md", "## Test Design\n")
        checker = install_checker(workspace, (
            'printf "%s\\n" "$0" > checker-path\n'
            '[ "$2" = plan_mid.md ] && exit 0\necho "drift in $2" >&2\nexit 1\n'
        ))

        reason = reason_of(run_gate_in_process())

        assert "- plan_alpha.md:\ndrift in plan_alpha.md\n- plan_zeta.md:\ndrift in plan_zeta.md\n\nHow" in reason
        assert "plan_mid.md" not in reason
        assert (workspace / "checker-path").read_text(encoding="utf-8") == f"{checker.resolve()}\n"

    def test_matches_the_test_design_heading_in_any_case_and_inside_a_longer_title(
        self, workspace, run_gate_in_process, checker_calls,
    ):
        write_doc(workspace, "plan_sample.md", "# Plan\n\n## 4. TEST DESIGN and coverage\n")
        checker_calls()

        assert "Missing planned test" in reason_of(run_gate_in_process())

    def test_checks_a_plan_that_opens_its_criteria_under_a_testable_acceptance_criteria_heading(
        self, workspace, run_gate_in_process, checker_calls,
    ):
        write_doc(workspace, "plan_sample.md", "# Plan\n\n## Testable Acceptance Criteria\n")
        checker_calls()

        assert "Missing planned test" in reason_of(run_gate_in_process())

    def test_still_blocks_naming_the_plan_when_the_checker_reports_drift_without_diagnostics(
        self, workspace, run_gate_in_process, checker_calls,
    ):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        checker_calls(diagnostics=b"")

        reason = reason_of(run_gate_in_process())

        assert "confirm:\n\n- plan_sample.md:\n\nHow to reconcile" in reason

    def test_prints_the_block_as_indented_json(self, workspace, run_gate):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        install_checker(workspace, "echo 'Missing planned test' >&2\nexit 1\n")

        result = run_gate(workspace)

        assert result.returncode == 0
        assert result.stdout.startswith('{\n  "decision": "block",\n  "reason": "Spec-driven coverage drift')
        assert result.stdout.endswith('"\n}\n')


class TestStopsThatAreAllowed:
    @pytest.mark.parametrize("plan_text", ["# Notes\n\n### Test Design\n", "# Notes\n\nTest design later.\n",
                                           "##\nNotes on the test design follow later.\n"],
                             ids=["test design only as an h3", "no test design heading",
                                  "bare h2 marker line above a test design mention"])
    def test_skips_an_informal_plan_without_an_h2_test_design_heading(
        self, workspace, run_gate_in_process, checker_calls, plan_text,
    ):
        write_doc(workspace, "plan_sample.md", plan_text)
        calls = checker_calls()

        assert_silent(run_gate_in_process())
        assert calls == []

    @pytest.mark.parametrize("status", [0, 2], ids=["clean coverage", "checker cannot run"])
    def test_allows_the_stop_unless_the_checker_reports_drift(
        self, workspace, run_gate_in_process, checker_calls, status,
    ):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        calls = checker_calls(diagnostics=b"coverage checker unavailable\n", status=status)

        assert_silent(run_gate_in_process())
        assert calls == [["coverage", "plan_sample.md"]]

    def test_stays_silent_when_the_directory_holds_no_plan(self, run_gate_in_process, checker_calls):
        calls = checker_calls()

        assert_silent(run_gate_in_process())
        assert calls == []

    def test_stays_silent_on_a_stop_its_own_block_caused(self, workspace, run_gate_in_process, checker_calls):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        calls = checker_calls()

        assert_silent(run_gate_in_process(stdin=json.dumps({"stop_hook_active": True})))
        assert calls == []

    @pytest.mark.parametrize("installed", [False, True], ids=["checker missing", "checker not executable"])
    def test_fails_open_when_the_checker_cannot_be_executed(self, workspace, run_gate_in_process, installed):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        if installed:
            install_checker(workspace, "echo drift >&2\nexit 1\n", executable=False)

        assert_silent(run_gate_in_process())

    def test_runs_the_checker_beside_its_hooks_directory_rather_than_one_installed_under_home(self, workspace, run_gate):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        write_checker(workspace / ".claude" / "scripts" / "check-spec-and-plan.py", "exit 0\n")
        install_checker(workspace, "echo 'drift seen by the checkout checker' >&2\nexit 1\n")

        result = run_gate(workspace)

        assert "drift seen by the checkout checker" in result.stdout, result.stderr

    def test_ignores_a_directory_named_like_a_plan(self, workspace, run_gate_in_process, checker_calls):
        (workspace / "plan_folder.md").mkdir()
        calls = checker_calls()

        assert_silent(run_gate_in_process())
        assert calls == []
