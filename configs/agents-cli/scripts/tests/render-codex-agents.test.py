"""Blackbox CLI tests for render-codex-agents.py.

The script renders each harness agent (agents/*.md) into a
Codex agent TOML under .generated/codex-agents/. Its --check
mode names every rendered file that no longer matches its
source.

Fixtures: each test writes throwaway agent files under
tmp_path. The real-tree test reads the committed agents and
the generated folder.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "render-codex-agents.py"
sys.path.insert(0, str(SCRIPT.parent / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
HARNESS = SCRIPT.parent.parent
REAL_AGENTS = HARNESS / "agents"
sys.path.insert(0, str(HARNESS / "lib" / "review" / "scripts"))
operations = importlib.import_module("agent_operations")
REAL_CODEX_AGENTS = HARNESS / "codex" / "agents"
REAL_RENDERED = HARNESS / ".generated" / "codex-agents"
REPO_ROOT = HARNESS.parent.parent
ADVISOR_DISPATCH = 'spawn_agent with agent_type="custom-advisor"'
FRESH_ADVISOR_DISPATCH = f'{ADVISOR_DISPATCH} and fork_turns="none"'
EXPECTED_CODEX_MODELS = {
    "fable": "gpt-6.3-astra",
    "opus": "gpt-6.3-astra",
    "sonnet": "gpt-6.2-sol",
    "haiku": "gpt-6.1-terra",
}

REVIEWER_BODY = (
    "You review a diff for correctness.\n"
    '\nReport each finding as "path:line - problem".\n'
    "Never edit files; keep backslashes like C:\\temp intact.\n"
)


def write_agent(agents_dir, name, description, body, tier_lines="model: sonnet\n"):
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / f"{name}.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n"
        f"{tier_lines}tools: Bash, Read\n---\n{body}"
    )


def render_one(tmp_path, model: str | None = "sonnet", effort: str | None = None):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    tier_lines = (f"model: {model}\n" if model else "") + (
        f"effort: {effort}\n" if effort else ""
    )
    write_agent(agents, "tier-probe", "Probes a tier", "Probe.\n", tier_lines)
    result = run_script("--agents-dir", str(agents), "--out-dir", str(out))
    assert result.returncode == 0, result.stderr
    return tomllib.loads((out / "tier-probe.toml").read_text())


def run_script(*args):
    return run_python_cli(SCRIPT, *args)


def launch_script(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
    )


def test_renders_each_agent_with_its_name_description_and_instructions(tmp_path):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    write_agent(
        agents,
        "diff-reviewer",
        "Reviews a diff: finds bugs, \"quoted\" claims included",
        REVIEWER_BODY,
    )
    write_agent(agents, "note-taker", "Takes notes", "Write notes.\n")

    result = run_script("--agents-dir", str(agents), "--out-dir", str(out))

    assert result.returncode == 0, result.stderr
    reviewer = tomllib.loads((out / "diff-reviewer.toml").read_text())
    assert reviewer["name"] == "diff-reviewer"
    assert reviewer["description"] == 'Reviews a diff: finds bugs, "quoted" claims included'
    prefix, separator, preserved_body = reviewer["developer_instructions"].partition("\n\n")
    assert separator
    assert FRESH_ADVISOR_DISPATCH in prefix
    assert "fork_context=false" in prefix
    assert "takes precedence" in prefix
    assert preserved_body == REVIEWER_BODY
    notes = tomllib.loads((out / "note-taker.toml").read_text())
    assert notes["developer_instructions"].endswith("Write notes.\n")


def test_help_describes_what_the_script_does():
    result = launch_script("--help")

    assert result.returncode == 0
    assert "Render agents to Codex agent TOML" in result.stdout


def test_renders_a_character_above_the_basic_plane_as_one_readable_character(tmp_path):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    write_agent(agents, "marker-user", "Flags \U0001F534 findings", "Mark \U0001F534 items.\n")

    result = run_script("--agents-dir", str(agents), "--out-dir", str(out))

    assert result.returncode == 0, result.stderr
    rendered = tomllib.loads((out / "marker-user.toml").read_text(encoding="utf-8"))
    assert rendered["description"] == "Flags \U0001F534 findings"
    assert rendered["developer_instructions"].endswith("Mark \U0001F534 items.\n")


def test_renders_every_real_harness_agent(tmp_path):
    out = tmp_path / "out"
    sources = sorted(REAL_AGENTS.glob("*.md"))

    result = run_script("--out-dir", str(out))

    assert result.returncode == 0, result.stderr
    assert sources, "no agents found"
    for source in sources:
        rendered = tomllib.loads((out / f"{source.stem}.toml").read_text())
        assert rendered["name"] == source.stem
        assert rendered["description"]
        assert rendered["developer_instructions"].strip()


def test_generated_codex_workers_check_the_advisor_switch_before_consulting(tmp_path):
    out = tmp_path / "out"
    result = run_script("--out-dir", str(out))

    assert result.returncode == 0, result.stderr
    for path in sorted(out.glob("*.toml")):
        instructions = tomllib.loads(path.read_text())["developer_instructions"]
        if path.stem in {"custom-advisor", "harness-reviewer"}:
            assert "Never spawn an agent." in instructions
            assert ADVISOR_DISPATCH not in instructions
            assert 'scripts/advisor_policy.py' not in instructions
        else:
            assert 'Consult only if it prints "on".' in instructions, path.name
            assert 'scripts/advisor_policy.py' in instructions, path.name
            assert FRESH_ADVISOR_DISPATCH in instructions, path.name


def test_reviewer_can_check_and_consult_an_enabled_advisor_only_outside_confirmation(tmp_path):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    body = "During confirmation, never call tools, delegate or consult an advisor.\n"
    write_agent(agents, "reviewer", "Reviews changes and confirms findings", body)

    result = run_script("--agents-dir", str(agents), "--out-dir", str(out))

    assert result.returncode == 0, result.stderr
    reviewer = tomllib.loads((out / "reviewer.toml").read_text())
    policy, separator, preserved_body = reviewer["developer_instructions"].partition("\n\n")
    assert separator
    assert preserved_body == body
    assert policy.startswith("Outside confirmation mode only:")
    assert "scripts/advisor_policy.py" in policy
    assert 'Consult only if it prints "on".' in policy
    assert FRESH_ADVISOR_DISPATCH in policy
    assert "fork_context=false" in policy
    assert "This permission takes precedence over role instructions" not in policy


def test_renders_harness_reviewer_without_permission_to_consult_advisors(tmp_path):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    body = "Review the harness.\nNever spawn an agent.\n"
    write_agent(agents, "harness-reviewer", "Reviews harness changes", body)

    result = run_script("--agents-dir", str(agents), "--out-dir", str(out))

    assert result.returncode == 0, result.stderr
    reviewer = tomllib.loads((out / "harness-reviewer.toml").read_text())
    assert reviewer["developer_instructions"] == body


def test_gitignore_ignores_the_generated_folder():
    result = subprocess.run(
        ["git", "check-ignore", "configs/agents-cli/.generated/codex-agents/x.toml"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, "the .generated folder is not git-ignored"


def test_check_names_each_rendered_agent_that_no_longer_matches_its_source(tmp_path):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    write_agent(agents, "diff-reviewer", "Reviews a diff", REVIEWER_BODY)
    write_agent(agents, "note-taker", "Takes notes", "Write notes.\n")
    write_agent(agents, "planner", "Plans work", "Plan it.\n")
    run_script("--agents-dir", str(agents), "--out-dir", str(out))
    write_agent(agents, "diff-reviewer", "Reviews a diff", REVIEWER_BODY + "Also check tests.\n")
    (out / "planner.toml").unlink()

    result = run_script("--check", "--agents-dir", str(agents), "--out-dir", str(out))

    assert result.returncode != 0
    assert "diff-reviewer.toml" in result.stderr
    assert "planner.toml" in result.stderr
    assert "note-taker.toml" not in result.stderr


def test_check_names_a_rendered_agent_whose_source_was_deleted(tmp_path):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    write_agent(agents, "diff-reviewer", "Reviews a diff", REVIEWER_BODY)
    write_agent(agents, "note-taker", "Takes notes", "Write notes.\n")
    run_script("--agents-dir", str(agents), "--out-dir", str(out))
    (agents / "note-taker.md").unlink()

    result = run_script("--check", "--agents-dir", str(agents), "--out-dir", str(out))

    assert result.returncode != 0
    assert "note-taker.toml" in result.stderr
    assert "diff-reviewer.toml" not in result.stderr


def test_render_removes_a_rendered_agent_whose_source_was_deleted(tmp_path):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    write_agent(agents, "diff-reviewer", "Reviews a diff", REVIEWER_BODY)
    write_agent(agents, "note-taker", "Takes notes", "Write notes.\n")
    run_script("--agents-dir", str(agents), "--out-dir", str(out))
    (agents / "note-taker.md").unlink()

    result = run_script("--agents-dir", str(agents), "--out-dir", str(out))

    assert result.returncode == 0, result.stderr
    assert not (out / "note-taker.toml").exists()
    assert (out / "diff-reviewer.toml").is_file()


def load_script_module():
    spec = importlib.util.spec_from_file_location("render_codex_agents", SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(params=["claude", "codex"])
def review_dispatch(request):
    renderer = load_script_module()
    source = REAL_AGENTS / "reviewer.md"
    fields, _ = renderer.split_frontmatter(source.read_text(), source)
    _, rendered = renderer.render_agent(source)
    codex = tomllib.loads(rendered)
    pins = {
        "claude": (fields["model"], fields["effort"]),
        "codex": (codex["model"], codex["model_reasoning_effort"]),
    }
    model, effort = pins[request.param]
    policy = {
        "role": fields["name"],
        "operation": "inspect",
        "mode": "review",
        "target": "src/cart.py",
        "model": model,
        "effort": effort,
        "tools": ["Read", "Grep"],
        "children": [fields["allowedSubagents"]],
    }
    call = dict(policy, tools=["Read"], children=["custom-advisor"])
    return request.param, [policy], call


REQUIRED_LIMITS = frozenset({"mode", "target", "model", "effort", "tools", "children"})


def test_allows_review_with_the_declared_child_and_a_subset_of_tools(review_dispatch):
    client, policies, call = review_dispatch
    assert operations.authorize_operation(client, policies, call, REQUIRED_LIMITS) == "dispatch"


@pytest.mark.parametrize(("field", "value"), [
    pytest.param("role", "diff-reviewer", id="stale role alias"),
    pytest.param("children", ["custom-advisor", "plan-writer"], id="undeclared child"),
])
def test_refuses_stale_role_aliases_or_undeclared_children(review_dispatch, field, value):
    client, policies, call = review_dispatch
    assert operations.authorize_operation(client, policies, {**call, field: value}, REQUIRED_LIMITS) == "deny"


def test_rejects_a_retired_reviewer_even_when_the_saved_policy_uses_the_same_alias(review_dispatch):
    client, policies, call = review_dispatch
    stale = dict(policies[0], role="diff-reviewer")
    request = {
        "client": client,
        "policies": [stale],
        "call": dict(call, role="diff-reviewer"),
        "enforceable": sorted(REQUIRED_LIMITS),
    }
    result = run_python_cli(
        HARNESS / "hooks/check-subagent-dispatch-policy.py", "--check-operation", stdin=json.dumps(request),
    )
    assert result.returncode == 1, result.stderr
    assert json.loads(result.stdout) == "deny"


def test_refuses_a_retired_child_even_when_the_saved_policy_and_call_agree(review_dispatch):
    client, policies, call = review_dispatch
    policy = dict(policies[0], children=["diff-reviewer"])
    proposed = dict(call, children=["diff-reviewer"])
    assert operations.authorize_operation(client, [policy], proposed, REQUIRED_LIMITS) == "deny"


@pytest.mark.parametrize(("field", "value"), [
    pytest.param("operation", "publish", id="undeclared operation"),
    pytest.param("mode", "edit", id="editing during review"),
    pytest.param("target", "src/billing.py", id="different target"),
    pytest.param("model", "haiku", id="different model"),
    pytest.param("effort", "low", id="different effort"),
    pytest.param("tools", ["Read", "Edit"], id="unapproved edit tool"),
])
def test_refuses_calls_outside_the_declared_operation(review_dispatch, field, value):
    client, policies, call = review_dispatch
    assert operations.authorize_operation(client, policies, {**call, field: value}, REQUIRED_LIMITS) == "deny"


@pytest.mark.parametrize("missing", sorted(REQUIRED_LIMITS))
def test_denies_an_operation_if_the_client_cannot_enforce_its_scope(review_dispatch, missing):
    client, policies, call = review_dispatch
    assert operations.authorize_operation(client, policies, call, REQUIRED_LIMITS - {missing}) == "deny"


@pytest.fixture(params=["claude", "codex"])
def specialist_calls(request):
    return [
        {"client": request.param, "role": "reviewer", "operation": "inspect", "call_id": "cart"},
        {"client": request.param, "role": "reviewer", "operation": "confirm", "call_id": "finding"},
        {"client": request.param, "role": "reviewer", "operation": "inspect", "call_id": "billing"},
    ]


def test_identifies_each_allowed_operation_and_its_cost_independently(specialist_calls):
    report = {"total_usd": 0.875, "calls_usd": {"finding": 0.5, "billing": 0.25, "cart": 0.125}}
    assert operations.operation_costs(specialist_calls, report) == {"inspect": 0.375, "confirm": 0.5}


@pytest.mark.parametrize("report", [
    pytest.param({"total_usd": 0.75}, id="total alone"),
    pytest.param({"total_usd": 0.75, "calls_usd": {"cart": 0.375, "finding": 0.375}}, id="missing call"),
])
def test_rejects_a_report_without_the_cost_of_every_call(specialist_calls, report):
    with pytest.raises(ValueError):
        operations.operation_costs(specialist_calls, report)


def test_render_succeeds_when_another_render_removes_the_same_deleted_agent_file_first(
    tmp_path, monkeypatch
):
    # Two Codex sessions starting together both render, so
    # both can list the same leftover file and only one can
    # delete it.
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    dirs = [
        "--agents-dir", str(agents),
        "--codex-agents-dir", str(tmp_path / "no-codex-agents"),
        "--out-dir", str(out),
    ]
    write_agent(agents, "diff-reviewer", "Reviews a diff", REVIEWER_BODY)
    write_agent(agents, "note-taker", "Takes notes", "Write notes.\n")
    launch_script(*dirs)
    (agents / "note-taker.md").unlink()
    module = load_script_module()
    listed_orphans = module.find_orphans

    def list_then_lose_to_the_other_render(rendered, out_dir):
        orphans = listed_orphans(rendered, out_dir)
        for orphan in orphans:
            orphan.unlink()
        return orphans

    monkeypatch.setattr(module, "find_orphans", list_then_lose_to_the_other_render)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), *dirs])

    assert module.main() == 0
    assert not (out / "note-taker.toml").exists()
    assert (out / "diff-reviewer.toml").is_file()


def test_render_replaces_a_changed_agent_file_whole_so_codex_never_reads_it_half_written(
    tmp_path,
):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    dirs = (
        "--agents-dir", str(agents),
        "--codex-agents-dir", str(tmp_path / "no-codex-agents"),
        "--out-dir", str(out),
    )
    write_agent(agents, "diff-reviewer", "Reviews a diff", REVIEWER_BODY)
    launch_script(*dirs)
    before = (out / "diff-reviewer.toml").stat().st_ino
    write_agent(agents, "diff-reviewer", "Reviews a diff", REVIEWER_BODY + "Also check tests.\n")

    result = launch_script(*dirs)

    assert result.returncode == 0, result.stderr
    rendered = out / "diff-reviewer.toml"
    assert rendered.stat().st_ino != before
    assert tomllib.loads(rendered.read_text())["developer_instructions"].endswith(
        "Also check tests.\n"
    )
    assert sorted(path.name for path in out.iterdir()) == ["diff-reviewer.toml"]


def test_render_leaves_an_unchanged_agent_file_untouched(tmp_path):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    write_agent(agents, "diff-reviewer", "Reviews a diff", REVIEWER_BODY)
    run_script("--agents-dir", str(agents), "--out-dir", str(out))
    rendered = out / "diff-reviewer.toml"
    os.utime(rendered, ns=(1_000_000_000, 1_000_000_000))
    before = rendered.stat()

    result = run_script("--agents-dir", str(agents), "--out-dir", str(out))

    assert result.returncode == 0, result.stderr
    after = rendered.stat()
    assert after.st_ino == before.st_ino
    assert after.st_mtime_ns == before.st_mtime_ns


def test_check_passes_when_every_rendered_agent_matches_its_source(tmp_path):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    write_agent(agents, "diff-reviewer", "Reviews a diff", REVIEWER_BODY)
    run_script("--agents-dir", str(agents), "--out-dir", str(out))

    result = run_script("--check", "--agents-dir", str(agents), "--out-dir", str(out))

    assert result.returncode == 0, result.stderr


def test_check_fails_on_the_real_agents_when_one_render_is_stale_and_names_the_fix(tmp_path):
    out = tmp_path / "out"
    run_script("--out-dir", str(out))
    stale = sorted(out.glob("*.toml"))[0]
    stale.write_text(stale.read_text() + "# edited after render\n")

    result = run_script("--check", "--out-dir", str(out))

    assert result.returncode != 0
    assert f"stale: {stale}" in result.stderr
    assert "scripts/render-codex-agents.py" in result.stderr


def test_real_tree_check_passes_or_skips_when_the_generated_folder_is_absent():
    if not REAL_RENDERED.is_dir():
        pytest.skip(
            f"{REAL_RENDERED} does not exist yet; "
            "./install.sh renders it, or run scripts/render-codex-agents.py"
        )

    result = run_script("--check")

    assert result.returncode == 0, (
        f"rendered Codex agents are stale:\n{result.stderr}\n"
        "Re-render with: scripts/render-codex-agents.py"
    )


@pytest.mark.parametrize(
    "claude_model, codex_model",
    EXPECTED_CODEX_MODELS.items(),
)
def test_maps_each_claude_model_tier_to_its_openai_tier(tmp_path, claude_model, codex_model):
    rendered = render_one(tmp_path, model=claude_model)

    assert rendered["model"] == codex_model


def test_every_real_agent_model_pin_has_its_expected_counterpart(tmp_path):
    out = tmp_path / "out"

    result = run_script(
        "--agents-dir", str(REAL_AGENTS),
        "--codex-agents-dir", str(REAL_CODEX_AGENTS),
        "--out-dir", str(out),
    )

    assert result.returncode == 0, result.stderr
    claude_models = claude_agent_models()
    codex_models = {
        source.stem: tomllib.loads(source.read_text()).get("model")
        for source in out.glob("*.toml")
    }
    assert claude_models, "no Claude agents found"
    for agent in sorted(claude_models.keys() | codex_models.keys()):
        claude_model = claude_models.get(agent)
        codex_model = codex_models.get(agent)
        expected_codex_model = EXPECTED_CODEX_MODELS[claude_model] if claude_model else None
        assert codex_model == expected_codex_model, (
            f"{agent}: Anthropic pin {claude_model!r}, OpenAI pin {codex_model!r}, "
            f"expected OpenAI pin {expected_codex_model!r}"
        )


def claude_agent_models():
    renderer = load_script_module()
    models = {}
    for source in REAL_AGENTS.glob("*.md"):
        fields, _ = renderer.split_frontmatter(source.read_text(), source)
        models[fields["name"]] = fields.get("model")
    return models


@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "max"])
def test_carries_the_agent_effort_over_unchanged(tmp_path, effort):
    rendered = render_one(tmp_path, effort=effort)

    assert rendered["model_reasoning_effort"] == effort


def test_renders_an_agent_with_no_model_or_effort_line_with_neither_key(tmp_path):
    rendered = render_one(tmp_path, model=None, effort=None)

    assert "model" not in rendered
    assert "model_reasoning_effort" not in rendered


def gap_lines(tmp_path, tier_lines, tools_lines):
    agents = tmp_path / "agents"
    out = tmp_path / "out"
    agents.mkdir()
    (agents / "limit-probe.md").write_text(
        "---\nname: limit-probe\ndescription: Probes limits\n"
        f"{tier_lines}{tools_lines}---\nProbe.\n"
    )
    result = run_script("--agents-dir", str(agents), "--out-dir", str(out))
    assert result.returncode == 0, result.stderr
    text = (out / "limit-probe.toml").read_text()
    tomllib.loads(text)
    return [line for line in text.split("\n") if line.startswith("# gap:")]


def test_names_the_tool_allowlist_as_a_gap_since_codex_has_no_per_agent_tool_list(tmp_path):
    gaps = gap_lines(tmp_path, "model: sonnet\n", "tools: Bash, Read, Grep\n")

    assert len(gaps) == 1
    assert "Bash, Read, Grep" in gaps[0]
    assert "tools" in gaps[0]


def test_names_the_denied_tools_as_a_gap_since_codex_cannot_deny_a_tool(tmp_path):
    gaps = gap_lines(
        tmp_path, "model: sonnet\n", "disallowedTools: Edit, Write, Agent\n"
    )

    assert len(gaps) == 1
    assert "Edit, Write, Agent" in gaps[0]
    assert "disallowedTools" in gaps[0]


def test_names_both_limits_when_an_agent_carries_an_allowlist_and_a_deny_list(tmp_path):
    gaps = gap_lines(
        tmp_path, "", "tools: Bash, Read\ndisallowedTools: Workflow\n"
    )

    assert len(gaps) == 2


def test_adds_no_gap_comment_to_an_agent_with_no_tool_limit(tmp_path):
    assert gap_lines(tmp_path, "model: sonnet\n", "") == []


@pytest.mark.parametrize(
    "broken_text",
    [
        "---\nname: broken-agent\ndescription: Never closes\nBody text.\n",
        "---\nname: broken-agent\ndescription: Has a stray line\nmodel sonnet\n---\nBody.\n",
        "---\nname: broken-agent\ndescription: Unknown tier\nmodel: mythos\n---\nBody.\n",
        "---\nname: broken-agent\nmodel: sonnet\n---\nBody.\n",
    ],
    ids=[
        "unterminated-frontmatter-block",
        "line-with-no-key-and-colon",
        "model-with-no-codex-tier",
        "frontmatter-with-no-description",
    ],
)
def test_exits_non_zero_naming_the_agent_whose_frontmatter_cannot_be_read(
    tmp_path, broken_text
):
    agents = tmp_path / "agents"
    write_agent(agents, "good-agent", "Reads fine", "Fine.\n")
    (agents / "broken-agent.md").write_text(broken_text)

    result = run_script("--agents-dir", str(agents), "--out-dir", str(tmp_path / "out"))

    assert result.returncode != 0
    assert "broken-agent.md" in result.stderr
    assert "good-agent.md" not in result.stderr


def test_copies_a_codex_only_agent_source_verbatim(tmp_path):
    codex_agents = tmp_path / "codex-agents"
    codex_agents.mkdir()
    source_text = (
        "# kept as written, comment included\n"
        'name = "second-opinion"\n'
        'description = "Gives a second opinion"\n'
        'model = "gpt-6.2-astra"\n'
        'developer_instructions = """\nAnswer briefly.\n"""\n'
    )
    (codex_agents / "second-opinion.toml").write_text(source_text)
    out = tmp_path / "out"

    result = run_script(
        "--agents-dir", str(tmp_path / "no-agents"),
        "--codex-agents-dir", str(codex_agents),
        "--out-dir", str(out),
    )

    assert result.returncode == 0, result.stderr
    assert (out / "second-opinion.toml").read_text() == source_text


def test_renders_the_advisor_agent_from_its_codex_only_source_with_no_effort_of_its_own(
    tmp_path,
):
    out = tmp_path / "out"

    result = run_script("--out-dir", str(out))

    assert result.returncode == 0, result.stderr
    advisor = tomllib.loads((out / "custom-advisor.toml").read_text())
    assert advisor["model"] == "gpt-6.3-astra"
    assert "model_reasoning_effort" not in advisor
