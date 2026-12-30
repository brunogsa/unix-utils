"""Blackbox CLI tests for check-subagent-tool-permissions.py.

Each test pipes a PreToolUse JSON payload into the guard and
reads its decision: empty stdout is the guard's allow signal,
otherwise hookSpecificOutput.permissionDecision is.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "check-subagent-tool-permissions.py"
AGENTS_DIR = SCRIPT.parent.parent / "agents"
sys.path.insert(0, str(SCRIPT.resolve().parent.parent / "scripts/tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli


def _write_agent(home, agent_name, frontmatter):
    agents_dir = home / ".claude" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / f"{agent_name}.md").write_text(frontmatter, encoding="utf-8")


def _run_guard(payload, home):
    return run_python_cli(SCRIPT, stdin=json.dumps(payload), env={**os.environ, "HOME": str(home)})


@pytest.mark.parametrize("caller, child", [
    ("session-auditor", "general-purpose"),
    ("pr-writer", "mermaid-fixer"),
    ("pr-finalizer", "mermaid-fixer"),
])
@pytest.mark.parametrize("expected", ["allow", "deny"])
def test_audit_and_pr_agents_can_delegate_only_their_assigned_work(*, tmp_path, caller, child, expected):
    target = child if expected == "allow" else "spec-writer"
    _write_agent(tmp_path, caller, (AGENTS_DIR / f"{caller}.md").read_text())

    result = _run_guard(
        {"tool_name": "Agent", "agent_type": caller, "tool_input": {"subagent_type": target}}, tmp_path,
    )

    assert result.returncode == 0, result.stderr
    assert _decision(result) == expected


def _launch_guard(payload, home):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,

        # The inherited environment carries coverage's
        # subprocess hook, so only HOME is overridden.
        env={**os.environ, "HOME": str(home)},
    )


def _decision(result):
    if not result.stdout.strip():
        return "allow"
    output = json.loads(result.stdout)
    return output.get("hookSpecificOutput", {}).get("permissionDecision", "allow")


AGENT_AND_WORKFLOW_DISALLOWED = """---
name: GuardFixtureDisallowsAgentAndWorkflow
disallowedTools: Agent, Workflow
---
Fixture agent whose frontmatter disallows Agent and Workflow.
"""

# Truncated frontmatter: it opens with --- but never closes, so
# the guard cannot trust it has seen the whole restriction list.
TRUNCATED_DISALLOWED_TOOLS = """---
name: GuardFixtureMalformed
disallowedTools: Agent
"""

TRUNCATED_ALLOWED_SUBAGENTS = """---
name: GuardFixtureAllowedSubagentsMalformed
allowedSubagents: Explore
"""


class TestHappyPath:
    def test_should_deny_dispatching_the_agent_tool_when_the_calling_agents_frontmatter_disallows_it(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-disallows", AGENT_AND_WORKFLOW_DISALLOWED)

        result = _launch_guard({"tool_name": "Agent", "agent_type": "guard-fixture-disallows"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_dispatching_the_workflow_tool_when_the_calling_agents_frontmatter_disallows_it(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-disallows", AGENT_AND_WORKFLOW_DISALLOWED)

        result = _run_guard({"tool_name": "Workflow", "agent_type": "guard-fixture-disallows"}, tmp_path)

        assert _decision(result) == "deny"


class TestCornerCases:
    def test_should_allow_the_dispatch_when_the_requested_subagent_type_is_in_the_calling_agents_allowed_subagents_list(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-allowed-match", "---\nname: Fixture\nallowedSubagents: Explore, Grep\n---\nbody\n")

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": "guard-fixture-allowed-match", "tool_input": {"subagent_type": "Explore"}},
            tmp_path,
        )

        assert _decision(result) == "allow"

    def test_should_deny_dispatch_when_the_calling_agent_declares_no_allowed_subagents_key(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-no-allowed-key", "---\nname: Fixture\ndisallowedTools: Edit\n---\nbody\n")

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": "guard-fixture-no-allowed-key", "tool_input": {"subagent_type": "AnythingAtAll"}},
            tmp_path,
        )

        assert _decision(result) == "deny"

    def test_should_allow_dispatching_the_agent_tool_when_the_calling_agent_disallows_other_tools_but_not_agent(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-permits-agent", (
            "---\nname: guard-fixture-permits-agent\ndisallowedTools: Edit, NotebookEdit\nallowedSubagents: Explore\n---\n"
        ))

        result = _run_guard({
            "tool_name": "Agent", "agent_type": "guard-fixture-permits-agent", "tool_input": {"subagent_type": "Explore"},
        }, tmp_path)

        assert _decision(result) == "allow"

    def test_should_deny_the_dispatch_when_the_calling_agent_type_has_no_agent_file(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-unrelated", AGENT_AND_WORKFLOW_DISALLOWED)

        result = _run_guard({
            "tool_name": "Agent", "agent_type": "totally-unknown-agent", "tool_input": {"subagent_type": "Explore"},
        }, tmp_path)

        assert _decision(result) == "deny"

    def test_should_allow_the_dispatch_from_the_main_session_where_the_call_carries_no_calling_agent(self, tmp_path):
        result = _run_guard({"tool_name": "Agent"}, tmp_path)

        assert _decision(result) == "allow"


class TestFailureScenarios:
    def test_should_deny_the_dispatch_when_the_requested_subagent_type_is_absent_from_the_allowed_subagents_list(self, tmp_path):
        _write_agent(
            tmp_path,
            "guard-fixture-allowed-explore",
            "---\nname: Fixture\ndisallowedTools: Edit\nallowedSubagents: Explore\n---\nbody\n",
        )

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": "guard-fixture-allowed-explore", "tool_input": {"subagent_type": "Grep"}},
            tmp_path,
        )

        assert _decision(result) == "deny"

    def test_should_deny_every_dispatch_when_allowed_subagents_is_present_but_empty(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-allowed-empty", "---\nname: Fixture\nallowedSubagents:\n---\nbody\n")

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": "guard-fixture-allowed-empty", "tool_input": {"subagent_type": "Explore"}},
            tmp_path,
        )

        assert _decision(result) == "deny"

    def test_should_deny_the_dispatch_when_allowed_subagents_is_present_but_the_call_names_no_subagent_type(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-missing-type", "---\nname: Fixture\nallowedSubagents: Explore\n---\nbody\n")

        result = _run_guard({"tool_name": "Agent", "agent_type": "guard-fixture-missing-type"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_fail_closed_when_a_truncated_frontmatter_leaves_allowed_subagents_unparseable(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-allowed-malformed", TRUNCATED_ALLOWED_SUBAGENTS)

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": "guard-fixture-allowed-malformed", "tool_input": {"subagent_type": "Explore"}},
            tmp_path,
        )

        assert _decision(result) == "deny"

    def test_should_still_exit_0_when_a_truncated_frontmatter_leaves_allowed_subagents_unparseable(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-allowed-malformed", TRUNCATED_ALLOWED_SUBAGENTS)

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": "guard-fixture-allowed-malformed", "tool_input": {"subagent_type": "Explore"}},
            tmp_path,
        )

        assert result.returncode == 0

    def test_should_deny_fail_closed_when_a_truncated_frontmatter_leaves_disallowed_tools_unparseable(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-malformed", TRUNCATED_DISALLOWED_TOOLS)

        result = _run_guard({"tool_name": "Agent", "agent_type": "guard-fixture-malformed"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_still_exit_0_when_a_truncated_frontmatter_leaves_disallowed_tools_unparseable(self, tmp_path):
        _write_agent(tmp_path, "guard-fixture-malformed", TRUNCATED_DISALLOWED_TOOLS)

        result = _run_guard({"tool_name": "Agent", "agent_type": "guard-fixture-malformed"}, tmp_path)

        assert result.returncode == 0


IMPLEMENTATION_SPECIALISTS = ("direct-coder", "tdd-test-writer", "tdd-red-verifier", "tdd-green-coder")


class TestConfiguredTaskDelegation:
    @pytest.mark.parametrize("specialist", IMPLEMENTATION_SPECIALISTS)
    def test_should_allow_general_purpose_to_dispatch_each_implementation_specialist(self, tmp_path, specialist):
        _write_agent(tmp_path, "general-purpose", (AGENTS_DIR / "general-purpose.md").read_text())

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": "general-purpose", "tool_input": {"subagent_type": specialist}},
            tmp_path,
        )

        assert _decision(result) == "allow"

    @pytest.mark.parametrize("tool_input", [
        pytest.param({"subagent_type": "reviewer"}, id="unrelated-reviewer"),
        pytest.param({}, id="missing-child"),
    ])
    def test_should_deny_general_purpose_dispatch_to_an_unrelated_or_unnamed_agent(self, tmp_path, tool_input):
        _write_agent(tmp_path, "general-purpose", (AGENTS_DIR / "general-purpose.md").read_text())

        result = _run_guard({"tool_name": "Agent", "agent_type": "general-purpose", "tool_input": tool_input}, tmp_path)

        assert _decision(result) == "deny"

    @pytest.mark.parametrize("specialist", IMPLEMENTATION_SPECIALISTS)
    def test_should_deny_implementation_specialists_dispatching_the_task_owner(self, tmp_path, specialist):
        _write_agent(tmp_path, specialist, (AGENTS_DIR / f"{specialist}.md").read_text())

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": specialist, "tool_input": {"subagent_type": "general-purpose"}},
            tmp_path,
        )

        assert _decision(result) == "deny"

    def test_should_deny_the_red_verifier_starting_a_workflow(self, tmp_path):
        _write_agent(tmp_path, "tdd-red-verifier", (AGENTS_DIR / "tdd-red-verifier.md").read_text())

        result = _run_guard({"tool_name": "Workflow", "agent_type": "tdd-red-verifier"}, tmp_path)

        assert _decision(result) == "deny"


class TestConfiguredWorkerAdvisorAccess:
    @pytest.mark.parametrize("worker", ["direct-coder", "tdd-green-coder"])
    def test_should_allow_restricted_workers_to_consult_the_advisor(self, tmp_path, worker):
        _write_agent(tmp_path, worker, (AGENTS_DIR / f"{worker}.md").read_text())

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": worker, "tool_input": {"subagent_type": "custom-advisor"}},
            tmp_path,
        )

        assert _decision(result) == "allow"

    @pytest.mark.parametrize("worker", ["direct-coder", "tdd-green-coder"])
    def test_should_deny_unrelated_agents_for_restricted_workers(self, tmp_path, worker):
        _write_agent(tmp_path, worker, (AGENTS_DIR / f"{worker}.md").read_text())

        result = _run_guard(
            {"tool_name": "Agent", "agent_type": worker, "tool_input": {"subagent_type": "repo-green-runner"}},
            tmp_path,
        )

        assert _decision(result) == "deny"
