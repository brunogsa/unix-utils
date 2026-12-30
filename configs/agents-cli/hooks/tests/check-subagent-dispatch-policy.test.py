"""Blackbox CLI tests for model pins and advisor dispatch.

Each test pipes a PreToolUse JSON payload into the guard and
reads its decision: empty stdout is the guard's allow signal,
otherwise hookSpecificOutput.permissionDecision is.

Every agent file is a fixture under a tmp HOME, so no test
reads the real ~/.claude/agents.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "check-subagent-dispatch-policy.py"
sys.path.insert(0, str(SCRIPT.resolve().parent.parent / "scripts/tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

EXPLORE_AGENT = """---
name: Explore
model: opus
allowedModelOverrides: sonnet
---
Fixture mirroring the pinned Explore agent.
"""

TDD_CODER_AGENT = """---
name: tdd-green-coder
model: sonnet
allowedModelOverrides: opus
effort: medium
---
Fixture mirroring the pinned tdd-green-coder agent.
"""

GENERAL_PURPOSE_AGENT = """---
name: general-purpose
maxTurns: 128
deniedModels: fable
---
Fixture mirroring the unpinned general-purpose agent.
"""


def _write_agent(home, file_stem, frontmatter):
    agents_dir = home / ".claude" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / f"{file_stem}.md").write_text(frontmatter, encoding="utf-8")


def _run_guard(tool_input, home, script=SCRIPT, *, caller_agent_type=None, real_process=False):
    payload = {"tool_name": "Agent", "tool_input": tool_input}
    if caller_agent_type is not None:
        payload["agent_type"] = caller_agent_type
    if script == SCRIPT and not real_process:
        return run_python_cli(script, stdin=json.dumps(payload), env={**os.environ, "HOME": str(home)})
    return subprocess.run(
        [sys.executable, str(script)],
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


class TestHappyPath:
    def test_should_allow_the_dispatch_when_subagent_type_is_explore_and_no_model_is_given(self, tmp_path):
        _write_agent(tmp_path, "Explore", EXPLORE_AGENT)

        result = _run_guard({"subagent_type": "Explore"}, tmp_path, real_process=True)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_subagent_type_is_explore_and_the_model_is_its_opus_default(self, tmp_path):
        _write_agent(tmp_path, "Explore", EXPLORE_AGENT)

        result = _run_guard({"subagent_type": "Explore", "model": "opus"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_subagent_type_is_explore_and_the_model_is_the_sonnet_override_its_agent_file_declares(self, tmp_path):
        _write_agent(tmp_path, "Explore", EXPLORE_AGENT)

        result = _run_guard({"subagent_type": "Explore", "model": "sonnet"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_subagent_type_is_tdd_green_coder_and_no_model_is_given_so_its_sonnet_default_binds(self, tmp_path):
        _write_agent(tmp_path, "tdd-green-coder", TDD_CODER_AGENT)

        result = _run_guard({"subagent_type": "tdd-green-coder"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_subagent_type_is_tdd_green_coder_and_the_model_is_the_opus_override_its_agent_file_declares(self, tmp_path):
        _write_agent(tmp_path, "tdd-green-coder", TDD_CODER_AGENT)

        result = _run_guard({"subagent_type": "tdd-green-coder", "model": "opus"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_the_declared_override_is_named_as_a_full_model_id_rather_than_its_family_alias(self, tmp_path):
        _write_agent(tmp_path, "tdd-green-coder", TDD_CODER_AGENT)

        result = _run_guard({"subagent_type": "tdd-green-coder", "model": "claude-opus-5"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_subagent_type_is_fork_and_no_model_is_given_because_a_fork_runs_the_main_sessions_model(self, tmp_path):
        result = _run_guard({"subagent_type": "fork"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_subagent_type_is_fork_and_a_model_is_named_since_the_harness_ignores_that_model(self, tmp_path):
        result = _run_guard({"subagent_type": "fork", "model": "haiku"}, tmp_path)

        assert _decision(result) == "allow"


class TestCornerCases:
    def test_should_accept_the_first_entry_of_a_multi_entry_override_declaration_written_as_an_inline_list(self, tmp_path):
        _write_agent(
            tmp_path,
            "guard-fixture-overrides",
            "---\nname: guard-fixture-overrides\nmodel: haiku\nallowedModelOverrides: [sonnet, opus]\n---\nbody\n",
        )

        result = _run_guard({"subagent_type": "guard-fixture-overrides", "model": "sonnet"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_accept_the_last_entry_of_a_multi_entry_override_declaration_written_as_an_inline_list(self, tmp_path):
        _write_agent(
            tmp_path,
            "guard-fixture-overrides",
            "---\nname: guard-fixture-overrides\nmodel: haiku\nallowedModelOverrides: [sonnet, opus]\n---\nbody\n",
        )

        result = _run_guard({"subagent_type": "guard-fixture-overrides", "model": "opus"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_deny_a_model_absent_from_a_multi_entry_override_declaration(self, tmp_path):
        _write_agent(
            tmp_path,
            "guard-fixture-overrides",
            "---\nname: guard-fixture-overrides\nmodel: haiku\nallowedModelOverrides: [sonnet, opus]\n---\nbody\n",
        )

        result = _run_guard({"subagent_type": "guard-fixture-overrides", "model": "fable"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_the_dispatch_when_the_retired_lowercase_explore_resolves_no_pin_and_no_model_is_given(self, tmp_path):
        _write_agent(tmp_path, "Explore", EXPLORE_AGENT)

        result = _run_guard({"subagent_type": "explore"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_allow_the_dispatch_when_subagent_type_is_general_purpose_and_the_model_is_sonnet_which_is_not_on_its_denied_models_list(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_guard({"subagent_type": "general-purpose", "model": "sonnet"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_subagent_type_is_general_purpose_and_the_model_is_opus_which_is_not_on_its_denied_models_list(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_guard({"subagent_type": "general-purpose", "model": "opus"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_subagent_type_is_omitted_and_the_model_is_opus_since_it_resolves_to_general_purpose(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_guard({"model": "opus"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_the_dispatch_when_subagent_type_is_omitted_and_the_model_is_sonnet_since_it_resolves_to_general_purpose(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_guard({"model": "sonnet"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_deny_the_first_entry_of_a_multi_entry_denial_declaration_written_as_an_inline_list(self, tmp_path):
        _write_agent(
            tmp_path,
            "guard-fixture-denials",
            "---\nname: guard-fixture-denials\ndeniedModels: [opus, fable]\n---\nbody\n",
        )

        result = _run_guard({"subagent_type": "guard-fixture-denials", "model": "opus"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_the_last_entry_of_a_multi_entry_denial_declaration_written_as_an_inline_list(self, tmp_path):
        _write_agent(
            tmp_path,
            "guard-fixture-denials",
            "---\nname: guard-fixture-denials\ndeniedModels: [opus, fable]\n---\nbody\n",
        )

        result = _run_guard({"subagent_type": "guard-fixture-denials", "model": "fable"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_allow_a_model_absent_from_a_multi_entry_denial_declaration(self, tmp_path):
        _write_agent(
            tmp_path,
            "guard-fixture-denials",
            "---\nname: guard-fixture-denials\ndeniedModels: [opus, fable]\n---\nbody\n",
        )

        result = _run_guard({"subagent_type": "guard-fixture-denials", "model": "haiku"}, tmp_path)

        assert _decision(result) == "allow"


class TestFailureScenarios:
    def test_should_deny_the_dispatch_when_subagent_type_is_general_purpose_and_the_model_is_fable_which_its_denied_models_list_forbids(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_guard({"subagent_type": "general-purpose", "model": "fable"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_the_dispatch_when_subagent_type_is_general_purpose_and_no_model_is_given_same_as_any_other_unpinned_type(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_guard({"subagent_type": "general-purpose"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_the_dispatch_when_both_subagent_type_and_model_are_omitted_since_an_omitted_model_on_an_unpinned_type_is_always_denied(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_guard({}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_the_dispatch_when_subagent_type_is_explore_and_the_model_is_haiku_which_is_neither_its_opus_default_nor_its_sonnet_override(self, tmp_path):
        _write_agent(tmp_path, "Explore", EXPLORE_AGENT)

        result = _run_guard({"subagent_type": "Explore", "model": "haiku"}, tmp_path, real_process=True)

        assert _decision(result) == "deny"

    def test_should_deny_the_dispatch_when_subagent_type_is_explore_and_the_model_is_fable(self, tmp_path):
        _write_agent(tmp_path, "Explore", EXPLORE_AGENT)

        result = _run_guard({"subagent_type": "Explore", "model": "fable"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_the_dispatch_when_subagent_type_is_tdd_green_coder_and_the_model_is_neither_its_sonnet_pin_nor_a_declared_override(self, tmp_path):
        _write_agent(tmp_path, "tdd-green-coder", TDD_CODER_AGENT)

        result = _run_guard({"subagent_type": "tdd-green-coder", "model": "haiku"}, tmp_path)

        assert _decision(result) == "deny"


# The Codex cases below name OpenAI model ids through the same
# Claude-tier map the agent renderer uses, so a remap there
# moves the tests with it.
def _load_codex_renderer():
    render_script = SCRIPT.resolve().parents[1] / "scripts" / "render-codex-agents.py"
    spec = importlib.util.spec_from_file_location("render_codex_agents", render_script)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load render_codex_agents from {render_script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CODEX_RENDERER = _load_codex_renderer()
CODEX_MODEL_MAP = CODEX_RENDERER.MODEL_MAP


@pytest.fixture(params=["claude", "codex"])
def review_child(request, tmp_path):
    _write_agent(tmp_path, "reviewer", "---\nname: reviewer\nallowedSubagents: spec-writer\n---\n")
    _write_agent(tmp_path, "spec-writer", SONNET_ONLY_AGENT)
    _write_agent(tmp_path, "plan-writer", "---\nname: plan-writer\nmodel: sonnet\n---\n")

    def dispatch(role):
        if request.param == "claude":
            result = _run_guard({"subagent_type": role, "model": "sonnet"}, tmp_path, caller_agent_type="reviewer")
        else:
            result = _run_codex_guard(
                {"agent_type": role, "model": CODEX_MODEL_MAP["sonnet"], "fork_turns": "none"},
                tmp_path, caller_agent_type="reviewer",
            )
        assert result.returncode == 0, result.stderr
        return _decision(result)

    return dispatch


@pytest.mark.parametrize("role", [
    pytest.param("old-spec-writer", id="stale filename alias"),
    pytest.param("plan-writer", id="undeclared child with the same model"),
])
def test_reviewer_may_only_dispatch_the_declared_child_by_its_current_name(review_child, role):
    assert review_child("spec-writer") == "allow"
    assert review_child(role) == "deny"


CODEX_TURN_ID = "019a7c3e-5b21-7d40-9f8e-2c6b1a4d8e90"

SONNET_ONLY_AGENT = """---
name: spec-writer
model: sonnet
---
Fixture for a sonnet-pinned agent that declares no override.
"""

HARNESS_REVIEWER_AGENT = """---
name: harness-reviewer
model: opus
---
Never spawn an agent.
"""

CUSTOM_ADVISOR_CODEX_AGENT = f"""name = "custom-advisor"
description = "Fixture mirroring the Codex-only advisor agent."
model = "{CODEX_MODEL_MAP["opus"]}"
developer_instructions = \"\"\"
Advise only.
\"\"\"
"""


def _write_codex_only_agent(home, file_stem, toml_text):
    agents_dir = home / ".codex" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / f"{file_stem}.toml").write_text(toml_text, encoding="utf-8")


def _codex_payload(tool_input, caller_agent_type, tool_name):
    # turn_id is the field that marks a payload as Codex's.
    payload = {
        "hook_event_name": "PreToolUse",
        "turn_id": CODEX_TURN_ID,
        "tool_name": tool_name,
        "tool_input": tool_input,
    }
    if caller_agent_type is not None:
        payload["agent_type"] = caller_agent_type
    return json.dumps(payload)


def _run_codex_guard(tool_input, home, script=SCRIPT, *, caller_agent_type=None, tool_name="spawn_agent"):
    return run_python_cli(script, stdin=_codex_payload(tool_input, caller_agent_type, tool_name),
                          env={**os.environ, "HOME": str(home)})


def _run_codex_guard_process(tool_input, home, script=SCRIPT, *, caller_agent_type=None, tool_name="spawn_agent"):
    return subprocess.run(
        [sys.executable, str(script)],
        input=_codex_payload(tool_input, caller_agent_type, tool_name),
        capture_output=True,
        text=True,
        env={**os.environ, "HOME": str(home)},
    )


@pytest.fixture(params=["Agent", "spawn_agent", "collaborationspawn_agent"])
def dispatch_role(*, request, tmp_path):
    def dispatch(role, *, caller=None, model="sonnet"):
        if request.param == "Agent":
            result = _run_guard({"subagent_type": role, "model": model}, tmp_path, caller_agent_type=caller)
        else:
            result = _run_codex_guard(
                {"agent_type": role, "model": CODEX_MODEL_MAP[model]}, tmp_path,
                caller_agent_type=caller, tool_name=request.param,
            )
        assert result.returncode == 0, result.stderr
        return _decision(result)

    return dispatch


@pytest.mark.parametrize("caller, child", [
    ("session-auditor", "general-purpose"),
    ("pr-writer", "mermaid-fixer"),
    ("pr-finalizer", "mermaid-fixer"),
])
@pytest.mark.parametrize("expected", ["allow", "deny"])
def test_audit_and_pr_agents_can_delegate_only_their_assigned_work(*, tmp_path, dispatch_role, caller, child, expected):
    target = child if expected == "allow" else "spec-writer"
    for role in (caller, target):
        _write_agent(tmp_path, role, (SCRIPT.parent.parent / "agents" / f"{role}.md").read_text())

    model = {"general-purpose": "sonnet", "mermaid-fixer": "haiku", "spec-writer": "opus"}[target]
    assert dispatch_role(target, caller=caller, model=model) == expected


@pytest.mark.parametrize("filename, target, expected", [
    ("spec-writer", "spec-writer", "allow"),
    ("old-spec-writer", "spec-writer", "deny"),
    ("old-spec-writer", "old-spec-writer", "deny"),
])
def test_top_level_dispatch_requires_the_filename_to_match_the_declared_role(
    *, tmp_path, dispatch_role, filename, target, expected,
):
    _write_agent(tmp_path, filename, SONNET_ONLY_AGENT)

    assert dispatch_role(target) == expected


@pytest.mark.parametrize("tool_name", ["spawn_agent", "collaborationspawn_agent"])
def test_codex_denies_a_generated_role_after_its_shared_file_is_renamed(*, tmp_path, tool_name):
    _write_agent(tmp_path, "spec-writer", (SCRIPT.parent.parent / "agents/spec-writer.md").read_text())
    source = tmp_path / ".claude/agents/spec-writer.md"
    role, rendered = CODEX_RENDERER.render_agent(source)
    _write_codex_only_agent(tmp_path, role, rendered)
    request = {"agent_type": "spec-writer"}

    before = _run_codex_guard(request, tmp_path, tool_name=tool_name)
    assert before.returncode == 0, before.stderr
    assert _decision(before) == "allow"

    source.rename(source.with_name("old-spec-writer.md"))
    after = _run_codex_guard(request, tmp_path, tool_name=tool_name)
    assert after.returncode == 0, after.stderr
    assert _decision(after) == "deny"


@pytest.mark.parametrize("tool_name", ["spawn_agent", "collaborationspawn_agent"])
@pytest.mark.parametrize("filename, target, expected", [
    ("spec-writer", "spec-writer", "allow"),
    ("old-spec-writer", "spec-writer", "deny"),
    ("old-spec-writer", "old-spec-writer", "deny"),
])
def test_codex_only_dispatch_requires_the_filename_to_match_the_declared_role(
    *, tmp_path, tool_name, filename, target, expected,
):
    _write_codex_only_agent(tmp_path, filename, f'name = "spec-writer"\nmodel = "{CODEX_MODEL_MAP["sonnet"]}"\n')

    result = _run_codex_guard({"agent_type": target, "model": CODEX_MODEL_MAP["sonnet"]}, tmp_path, tool_name=tool_name)

    assert result.returncode == 0, result.stderr
    assert _decision(result) == expected


class TestCodexHappyPath:
    def test_should_allow_a_codex_worker_to_spawn_the_advisor_with_the_namespaced_tool(self, tmp_path, enabled_advisor_guard):
        result = _run_codex_guard_process(
            {"agent_type": "custom-advisor", "fork_turns": "none"}, tmp_path,
            enabled_advisor_guard, caller_agent_type="worker", tool_name="collaborationspawn_agent",
        )

        assert _decision(result) == "allow"

    def test_should_allow_a_codex_spawn_of_a_sonnet_pinned_agent_given_the_openai_model_its_sonnet_tier_maps_to(self, tmp_path):
        _write_agent(tmp_path, "spec-writer", SONNET_ONLY_AGENT)

        result = _run_codex_guard_process({"agent_type": "spec-writer", "model": CODEX_MODEL_MAP["sonnet"]}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_a_codex_spawn_of_a_pinned_agent_given_no_model_so_its_rendered_pin_binds(self, tmp_path):
        _write_agent(tmp_path, "spec-writer", SONNET_ONLY_AGENT)

        result = _run_codex_guard({"agent_type": "spec-writer"}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_a_codex_spawn_of_a_sonnet_pinned_agent_given_the_opus_openai_model_when_its_agent_file_declares_an_opus_override(self, tmp_path):
        _write_agent(tmp_path, "tdd-green-coder", TDD_CODER_AGENT)

        result = _run_codex_guard({"agent_type": "tdd-green-coder", "model": CODEX_MODEL_MAP["opus"]}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_a_codex_spawn_of_general_purpose_given_the_openai_model_shared_by_the_denied_fable_and_the_allowed_opus_tiers(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_codex_guard({"agent_type": "general-purpose", "model": CODEX_MODEL_MAP["fable"]}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_a_codex_spawn_with_no_agent_type_and_no_model_since_codex_forks_its_default_agent_from_the_session(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_codex_guard({"message": "Summarize the failing test log."}, tmp_path)

        assert _decision(result) == "allow"

    def test_should_allow_a_codex_spawn_of_a_codex_only_agent_given_no_model_so_the_model_in_its_codex_agent_file_binds(self, tmp_path, enabled_advisor_guard):
        _write_codex_only_agent(tmp_path, "custom-advisor", CUSTOM_ADVISOR_CODEX_AGENT)

        result = _run_codex_guard({"agent_type": "custom-advisor", "fork_turns": "none"}, tmp_path, enabled_advisor_guard)

        assert _decision(result) == "allow"

    def test_should_allow_a_legacy_codex_advisor_started_without_parent_history(self, tmp_path, enabled_advisor_guard):
        _write_codex_only_agent(tmp_path, "custom-advisor", CUSTOM_ADVISOR_CODEX_AGENT)

        result = _run_codex_guard_process({"agent_type": "custom-advisor", "fork_context": False}, tmp_path, enabled_advisor_guard)

        assert _decision(result) == "allow"


class TestCodexFailureScenarios:
    @pytest.mark.parametrize("tool_name", ["spawn_agent", "collaborationspawn_agent"])
    @pytest.mark.parametrize("history", [{}, {"fork_turns": "all"}, {"fork_turns": "2"}])
    def test_should_deny_a_codex_advisor_when_parent_history_would_be_inherited(self, tmp_path, tool_name, history, enabled_advisor_guard):
        _write_codex_only_agent(tmp_path, "custom-advisor", CUSTOM_ADVISOR_CODEX_AGENT)

        result = _run_codex_guard(
            {"agent_type": "custom-advisor", "task_name": "advisor", **history},
            tmp_path, enabled_advisor_guard, tool_name=tool_name,
        )

        assert _decision(result) == "deny"
        assert 'fork_turns="none"' in _deny_reason(result)

    @pytest.mark.parametrize("extra_args", [{}, {"fork_turns": "none"}])
    def test_should_deny_a_legacy_codex_advisor_started_with_parent_history(self, tmp_path, extra_args, enabled_advisor_guard):
        _write_codex_only_agent(tmp_path, "custom-advisor", CUSTOM_ADVISOR_CODEX_AGENT)

        result = _run_codex_guard(
            {"agent_type": "custom-advisor", "fork_context": True, **extra_args}, tmp_path, enabled_advisor_guard,
        )

        assert _decision(result) == "deny"
        assert "fork_context=false" in _deny_reason(result)

    @pytest.mark.parametrize("tool_name", ["spawn_agent", "collaborationspawn_agent"])
    def test_should_deny_a_codex_custom_advisor_spawning_another_custom_advisor(self, tmp_path, tool_name, enabled_advisor_guard):
        _write_codex_only_agent(tmp_path, "custom-advisor", CUSTOM_ADVISOR_CODEX_AGENT)

        result = _run_codex_guard(
            {"agent_type": "custom-advisor", "fork_turns": "none"}, tmp_path,
            enabled_advisor_guard, caller_agent_type="custom-advisor", tool_name=tool_name,
        )

        assert _decision(result) == "deny"
        assert "cannot spawn another custom-advisor" in _deny_reason(result)

    def test_should_deny_a_codex_spawn_of_a_sonnet_pinned_agent_given_the_opus_openai_model_when_no_override_is_declared(self, tmp_path):
        _write_agent(tmp_path, "spec-writer", SONNET_ONLY_AGENT)

        result = _run_codex_guard_process({"agent_type": "spec-writer", "model": CODEX_MODEL_MAP["opus"]}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_a_codex_spawn_of_a_pinned_agent_given_the_haiku_openai_model_which_is_neither_its_pin_nor_an_override(self, tmp_path):
        _write_agent(tmp_path, "tdd-green-coder", TDD_CODER_AGENT)

        result = _run_codex_guard({"agent_type": "tdd-green-coder", "model": CODEX_MODEL_MAP["haiku"]}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_a_codex_spawn_of_a_pinned_agent_given_an_openai_model_no_claude_tier_maps_to(self, tmp_path):
        _write_agent(tmp_path, "tdd-green-coder", TDD_CODER_AGENT)

        result = _run_codex_guard({"agent_type": "tdd-green-coder", "model": "gpt-6.2-luna"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_a_codex_spawn_of_general_purpose_given_no_model_same_as_any_other_unpinned_agent_type(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", GENERAL_PURPOSE_AGENT)

        result = _run_codex_guard({"agent_type": "general-purpose"}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_a_codex_spawn_of_an_unpinned_agent_given_an_openai_model_every_tier_mapping_to_it_is_denied(self, tmp_path):
        _write_agent(tmp_path, "general-purpose", """---
name: general-purpose
deniedModels: [fable, opus]
---
Fixture denying both tiers that share one OpenAI model.
""")

        result = _run_codex_guard({"agent_type": "general-purpose", "model": CODEX_MODEL_MAP["opus"]}, tmp_path)

        assert _decision(result) == "deny"

    def test_should_deny_a_codex_spawn_of_a_codex_only_agent_given_a_model_other_than_the_one_its_codex_agent_file_pins(self, tmp_path, enabled_advisor_guard):
        _write_codex_only_agent(tmp_path, "custom-advisor", CUSTOM_ADVISOR_CODEX_AGENT)

        result = _run_codex_guard(
            {"agent_type": "custom-advisor", "fork_turns": "none", "model": CODEX_MODEL_MAP["haiku"]},
            tmp_path, enabled_advisor_guard,
        )

        assert _decision(result) == "deny"
        assert "pinned to model=" in _deny_reason(result)


VENDOR_ADAPTER_NAME = "hook_vendor_adapter.py"
CODEX_AGENT_RENDERER_NAME = "render-codex-agents.py"
ADVISOR_POLICY_NAME = "advisor_policy.py"


def _install_guard_copy(root, *, with_adapter, with_renderer):
    """Lay out a copy of the guard as ~/.claude holds it, minus
    the dependencies a broken symlink would take away."""
    hooks = root / "hooks"
    (hooks / "lib").mkdir(parents=True)
    shutil.copy(SCRIPT, hooks / SCRIPT.name)
    if with_adapter:
        shutil.copy(SCRIPT.parent / "lib" / VENDOR_ADAPTER_NAME, hooks / "lib")
    if with_renderer:
        (root / "scripts").mkdir()
        shutil.copy(SCRIPT.parent.parent / "scripts" / CODEX_AGENT_RENDERER_NAME, root / "scripts")
    return hooks / SCRIPT.name


def _deny_reason(result):
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]


def _guard_with_advisor_policy(home, enabled):
    root = home / "install"
    script = _install_guard_copy(root, with_adapter=True, with_renderer=True)
    policy = (SCRIPT.parent.parent / "scripts" / ADVISOR_POLICY_NAME).read_text()
    assignment = f"ADVISOR_ENABLED = {enabled}"
    (root / "scripts" / ADVISOR_POLICY_NAME).write_text("\n".join(
        assignment if line.startswith("ADVISOR_ENABLED = ") else line for line in policy.splitlines()
    ), encoding="utf-8")
    return script


@pytest.fixture
def enabled_advisor_guard(tmp_path):
    return _guard_with_advisor_policy(tmp_path, True)


def _run_advisor_dispatch(home, script, tool_name, caller_agent_type):
    if caller_agent_type == "worker":
        _write_agent(home, "worker", "---\nname: worker\nallowedSubagents: custom-advisor\n---\n")
    if tool_name == "Agent":
        _write_agent(home, "custom-advisor", "---\nname: custom-advisor\nmodel: opus\n---\n")
        return _run_guard(
            {"subagent_type": "custom-advisor"}, home, script,
            caller_agent_type=caller_agent_type,
        )
    _write_codex_only_agent(home, "custom-advisor", CUSTOM_ADVISOR_CODEX_AGENT)
    return _run_codex_guard_process(
        {"agent_type": "custom-advisor", "fork_turns": "none"}, home, script,
        caller_agent_type=caller_agent_type, tool_name=tool_name,
    )


class TestAdvisorAvailability:
    @pytest.mark.parametrize("tool_name", ["Agent", "spawn_agent", "collaborationspawn_agent"])
    @pytest.mark.parametrize("caller_agent_type", [None, "worker"], ids=["main", "worker"])
    @pytest.mark.parametrize("enabled", [True, False], ids=["on", "off"])
    def test_should_apply_the_same_advisor_policy_to_main_sessions_and_workers(
        self, tmp_path, tool_name, caller_agent_type, enabled,
    ):
        script = _guard_with_advisor_policy(tmp_path, enabled)

        result = _run_advisor_dispatch(tmp_path, script, tool_name, caller_agent_type)

        assert result.returncode == 0, result.stderr
        if enabled:
            assert _decision(result) == "allow"
        else:
            assert _decision(result) == "deny"
            assert "custom-advisor is off" in _deny_reason(result)

    @pytest.mark.parametrize("tool_name", ["Agent", "spawn_agent", "collaborationspawn_agent"])
    def test_should_deny_only_advisor_dispatches_when_the_policy_is_missing(self, tmp_path, tool_name):
        script = _install_guard_copy(tmp_path / "install", with_adapter=True, with_renderer=True)
        _write_agent(tmp_path, "tdd-green-coder", TDD_CODER_AGENT)

        advisor = _run_advisor_dispatch(tmp_path, script, tool_name, "worker")
        if tool_name == "Agent":
            other = _run_guard({"subagent_type": "tdd-green-coder"}, tmp_path, script)
        else:
            other = _run_codex_guard_process({"agent_type": "tdd-green-coder"}, tmp_path, script, tool_name=tool_name)

        assert advisor.returncode == other.returncode == 0, (advisor.stderr, other.stderr)
        assert _decision(advisor) == "deny"
        assert ADVISOR_POLICY_NAME in _deny_reason(advisor)
        assert _decision(other) == "allow"


class TestHarnessReviewerDispatch:
    @pytest.mark.parametrize("tool_name", ["spawn_agent", "collaborationspawn_agent"])
    @pytest.mark.parametrize("tool_input", [
        {"agent_type": "custom-advisor", "fork_turns": "none"},
        {"agent_type": "spec-writer"},
        {"agent_type": "harness-reviewer", "fork_turns": "none"},
        {"message": "Inspect the test log."},
    ], ids=["advisor", "regular", "reviewer", "default"])
    def test_should_deny_every_child_spawn_by_a_harness_reviewer_even_with_advisor_enabled(
        self, tmp_path, enabled_advisor_guard, tool_name, tool_input,
    ):
        _write_codex_only_agent(tmp_path, "custom-advisor", CUSTOM_ADVISOR_CODEX_AGENT)
        _write_agent(tmp_path, "spec-writer", SONNET_ONLY_AGENT)
        _write_agent(tmp_path, "harness-reviewer", HARNESS_REVIEWER_AGENT)

        result = _run_codex_guard_process(
            tool_input, tmp_path, enabled_advisor_guard,
            caller_agent_type="harness-reviewer", tool_name=tool_name,
        )

        assert result.returncode == 0, result.stderr
        assert _decision(result) == "deny"
        assert "harness-reviewer" in _deny_reason(result)

    @pytest.mark.parametrize("enabled", [True, False], ids=["advisor-on", "advisor-off"])
    @pytest.mark.parametrize("tool_name,history", [
        ("spawn_agent", {"fork_turns": "none"}),
        ("collaborationspawn_agent", {"fork_turns": "none"}),
        ("spawn_agent", {"fork_context": False}),
    ], ids=["current-bare", "current-namespaced", "legacy"])
    def test_should_allow_harness_reviewer_started_without_parent_history(
        self, tmp_path, enabled, tool_name, history,
    ):
        script = _guard_with_advisor_policy(tmp_path, enabled)
        _write_agent(tmp_path, "harness-reviewer", HARNESS_REVIEWER_AGENT)

        result = _run_codex_guard_process(
            {"agent_type": "harness-reviewer", **history}, tmp_path, script, tool_name=tool_name,
        )

        assert result.returncode == 0, result.stderr
        assert _decision(result) == "allow"

    @pytest.mark.parametrize("enabled", [True, False], ids=["advisor-on", "advisor-off"])
    @pytest.mark.parametrize("tool_name", ["spawn_agent", "collaborationspawn_agent"])
    @pytest.mark.parametrize("history", [
        {}, {"fork_turns": "all"}, {"fork_turns": "2"},
        {"fork_context": True}, {"fork_context": True, "fork_turns": "none"},
    ], ids=["omitted", "all", "partial", "legacy-inherited", "mixed"])
    def test_should_deny_harness_reviewer_started_with_parent_history(
        self, tmp_path, enabled, tool_name, history,
    ):
        script = _guard_with_advisor_policy(tmp_path, enabled)
        _write_agent(tmp_path, "harness-reviewer", HARNESS_REVIEWER_AGENT)

        result = _run_codex_guard_process(
            {"agent_type": "harness-reviewer", **history}, tmp_path, script, tool_name=tool_name,
        )

        assert result.returncode == 0, result.stderr
        assert _decision(result) == "deny"
        assert 'fork_turns="none"' in _deny_reason(result)


class TestUnloadableDependency:
    def test_should_deny_a_claude_dispatch_naming_the_vendor_adapter_when_it_cannot_load(self, tmp_path):
        _write_agent(tmp_path, "tdd-green-coder", TDD_CODER_AGENT)
        script = _install_guard_copy(tmp_path / "install", with_adapter=False, with_renderer=True)

        result = _run_guard({"subagent_type": "tdd-green-coder"}, tmp_path, script=script)

        assert _decision(result) == "deny"
        assert VENDOR_ADAPTER_NAME in _deny_reason(result)
        assert "install.sh" in _deny_reason(result)

    def test_should_deny_a_codex_spawn_naming_the_vendor_adapter_when_it_cannot_load(self, tmp_path):
        _write_agent(tmp_path, "spec-writer", SONNET_ONLY_AGENT)
        script = _install_guard_copy(tmp_path / "install", with_adapter=False, with_renderer=True)

        result = _run_codex_guard_process({"agent_type": "spec-writer"}, tmp_path, script=script)

        assert _decision(result) == "deny"
        assert VENDOR_ADAPTER_NAME in _deny_reason(result)
        assert "install.sh" in _deny_reason(result)

    def test_should_deny_a_codex_spawn_naming_the_agent_renderer_when_its_model_map_cannot_load(self, tmp_path):
        _write_agent(tmp_path, "spec-writer", SONNET_ONLY_AGENT)
        script = _install_guard_copy(tmp_path / "install", with_adapter=True, with_renderer=False)

        result = _run_codex_guard_process({"agent_type": "spec-writer"}, tmp_path, script=script)

        assert _decision(result) == "deny"
        assert CODEX_AGENT_RENDERER_NAME in _deny_reason(result)
        assert "install.sh" in _deny_reason(result)
