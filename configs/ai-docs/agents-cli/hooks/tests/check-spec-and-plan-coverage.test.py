import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

HOOKS_DIR = Path(__file__).resolve().parent.parent
GATE = HOOKS_DIR / "check-spec-and-plan-coverage.py"
SHIM = HOOKS_DIR / "check-spec-and-plan-coverage.sh"
LEGACY_ALIAS = HOOKS_DIR / "claude-sdd-stop-hook.sh"
BLOCKED = 2
RECONCILE_RULES = (
    "How to reconcile (Test Design is the source of truth for test titles):\n"
    "- Twin - a FAIL line that is a clear rename/typo/whitespace variant of a real title on the "
    "other side: align the CITATION (a per-task Tests-planned entry or an AC citation) to the "
    "Test Design title. Only if Test Design is itself the lone dissenter is the typo there.\n"
    "- Genuine gap - a cited/planned test that exists nowhere, a missing AC header, a designed "
    "test in no task: INTERVIEW the user before editing; it needs the plan author's intent.\n"
    "- NEVER delete a planned test, invent a Test Design line, or fabricate an AC header/citation "
    "to force the gates green. Residual drift is fine - one honest pass, no looping (this handoff "
    "won't re-block).\n"
    "\n"
    "Re-run to confirm: ~/unix-utils/configs/ai-docs/agents-cli/scripts/check-spec-and-plan coverage <plan> [<spec>]."
)


@pytest.fixture
def workspace(tmp_path):
    """A copy of the hooks beside an empty scripts directory,
    the checkout layout the gate resolves its checker through.
    HOME is the workspace and holds no .claude install."""
    hooks = tmp_path / "agents-cli" / "hooks"
    hooks.mkdir(parents=True)
    (tmp_path / "agents-cli" / "scripts").mkdir()
    for source in (GATE, SHIM):
        shutil.copy2(source, hooks / source.name)
    (hooks / LEGACY_ALIAS.name).symlink_to(SHIM.name)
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
    return write_checker(workspace / "agents-cli" / "scripts" / "check-spec-and-plan", body, executable)


def recording_checker(home, diagnostics="Missing planned test", status=1):
    # Appends each call's arguments, one per line, then a
    # separator, so a multi-plan run shows every call.
    return install_checker(home, (
        "printf '%s\\n' \"$@\" >> arguments\necho --- >> arguments\n"
        f"printf '%s\\n' '{diagnostics}' >&2\nexit {status}\n"
    ))


def write_doc(workspace, name, text):
    (workspace / name).write_text(text, encoding="utf-8")


def run_gate(workspace, stdin="{}", argv=None):
    return subprocess.run(
        argv or [sys.executable, str(hook_copy(workspace, GATE.name))], cwd=workspace, input=stdin, capture_output=True, text=True,
        timeout=30, env=with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(workspace), "LANG": "C.UTF-8"}),
    )


def reason_of(result):
    decision = json.loads(result.stdout)
    assert decision["decision"] == "block"
    return decision["reason"]


def recorded_calls(workspace):
    text = (workspace / "arguments").read_text(encoding="utf-8")
    return [call.split("\n") for call in text.strip("\n").split("\n---") if call.strip("\n")]


def assert_silent(result):
    assert (result.returncode, result.stdout) == (0, ""), result.stderr


class TestCoverageDriftBlock:
    @pytest.mark.parametrize(("spec_text", "expected_args"), [
        ("# Spec\n", ["coverage", "plan_sample.md"]),
        ("### AC-1: proof\n", ["coverage", "plan_sample.md", "spec_sample.md"]),
    ], ids=["spec without acceptance criteria", "spec with acceptance criteria"])
    def test_passes_the_spec_only_when_it_carries_acceptance_criteria(self, workspace, spec_text, expected_args):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        write_doc(workspace, "spec_sample.md", spec_text)
        recording_checker(workspace)

        assert "Missing planned test" in reason_of(run_gate(workspace))
        assert [line for line in recorded_calls(workspace)[0] if line] == expected_args

    def test_blocks_with_the_itemized_drift_and_the_reconcile_rules(self, workspace):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        install_checker(workspace, "echo 'FAIL: AC-2 cites no test' >&2\necho >&2\necho 'FAIL: T3 in no task'\nexit 1\n")

        reason = reason_of(run_gate(workspace))

        assert reason == (
            "Spec-driven coverage drift in CWD spec/plan docs - reconcile it, then re-run the gates to confirm:\n"
            "\n"
            "- plan_sample.md:\nFAIL: AC-2 cites no test\nFAIL: T3 in no task\n"
            "\n" + RECONCILE_RULES
        )

    def test_itemizes_each_drifting_plan_in_name_order_and_skips_a_clean_one(self, workspace):
        for slug in ("zeta", "alpha", "mid"):
            write_doc(workspace, f"plan_{slug}.md", "## Test Design\n")
        install_checker(workspace, '[ "$2" = plan_mid.md ] && exit 0\necho "drift in $2" >&2\nexit 1\n')

        reason = reason_of(run_gate(workspace))

        assert "- plan_alpha.md:\ndrift in plan_alpha.md\n- plan_zeta.md:\ndrift in plan_zeta.md\n\nHow" in reason
        assert "plan_mid.md" not in reason

    def test_matches_the_test_design_heading_in_any_case_and_inside_a_longer_title(self, workspace):
        write_doc(workspace, "plan_sample.md", "# Plan\n\n## 4. TEST DESIGN and coverage\n")
        recording_checker(workspace)

        assert "Missing planned test" in reason_of(run_gate(workspace))

    def test_still_blocks_naming_the_plan_when_the_checker_reports_drift_without_diagnostics(self, workspace):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        install_checker(workspace, "exit 1\n")

        reason = reason_of(run_gate(workspace))

        assert "confirm:\n\n- plan_sample.md:\n\nHow to reconcile" in reason

    def test_prints_the_block_as_indented_json(self, workspace):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        recording_checker(workspace)

        result = run_gate(workspace)

        assert result.returncode == 0
        assert result.stdout.startswith('{\n  "decision": "block",\n  "reason": "Spec-driven coverage drift')
        assert result.stdout.endswith('"\n}\n')


class TestStopsThatAreAllowed:
    @pytest.mark.parametrize("plan_text", ["# Notes\n\n### Test Design\n", "# Notes\n\nTest design later.\n",
                                           "##\nNotes on the test design follow later.\n"],
                             ids=["test design only as an h3", "no test design heading",
                                  "bare h2 marker line above a test design mention"])
    def test_skips_an_informal_plan_without_an_h2_test_design_heading(self, workspace, plan_text):
        write_doc(workspace, "plan_sample.md", plan_text)
        recording_checker(workspace)

        assert_silent(run_gate(workspace))
        assert not (workspace / "arguments").exists()

    @pytest.mark.parametrize("status", [0, 2], ids=["clean coverage", "checker cannot run"])
    def test_allows_the_stop_unless_the_checker_reports_drift(self, workspace, status):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        recording_checker(workspace, "coverage checker unavailable", status)

        assert_silent(run_gate(workspace))

    def test_stays_silent_when_the_directory_holds_no_plan(self, workspace):
        recording_checker(workspace)

        assert_silent(run_gate(workspace))

    def test_stays_silent_on_a_stop_its_own_block_caused(self, workspace):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        recording_checker(workspace)

        assert_silent(run_gate(workspace, stdin=json.dumps({"stop_hook_active": True})))

    @pytest.mark.parametrize("installed", [False, True], ids=["checker missing", "checker not executable"])
    def test_fails_open_when_the_checker_cannot_be_executed(self, workspace, installed):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        if installed:
            install_checker(workspace, "echo drift >&2\nexit 1\n", executable=False)

        assert_silent(run_gate(workspace))

    def test_runs_the_checker_beside_its_hooks_directory_rather_than_one_installed_under_home(self, workspace):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        write_checker(workspace / ".claude" / "scripts" / "check-spec-and-plan", "exit 0\n")
        install_checker(workspace, "echo 'drift seen by the checkout checker' >&2\nexit 1\n")

        result = run_gate(workspace)

        assert "drift seen by the checkout checker" in result.stdout, result.stderr

    def test_ignores_a_directory_named_like_a_plan(self, workspace):
        (workspace / "plan_folder.md").mkdir()
        recording_checker(workspace)

        assert_silent(run_gate(workspace))


class TestLegacyShellRegistrations:
    @pytest.mark.parametrize("entry", [SHIM, LEGACY_ALIAS], ids=["shim", "alias"])
    def test_blocks_on_drift_through_a_legacy_name(self, workspace, entry):
        write_doc(workspace, "plan_sample.md", "## Test Design\n")
        recording_checker(workspace)

        argv = ["bash", str(hook_copy(workspace, entry.name))]

        assert "Missing planned test" in reason_of(run_gate(workspace, argv=argv))

    # Claude Code blocks only on exit 2, so a gate crash
    # (python exits 1) must still block the stop.
    def test_blocks_the_stop_when_the_python_gate_crashes(self, workspace):
        shim = workspace / SHIM.name
        shim.write_text(SHIM.read_text(encoding="utf-8"), encoding="utf-8")
        (workspace / GATE.name).write_text("raise RuntimeError('coverage gate broke')\n", encoding="utf-8")

        result = run_gate(workspace, argv=["bash", str(shim)])

        assert result.returncode == BLOCKED
        assert "coverage gate broke" in result.stderr
