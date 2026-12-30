#!/usr/bin/env python3
"""check-subagent-dispatch-policy - PreToolUse hard-deny gate
for Agent tool model pins and custom-advisor dispatch.

Usage (Claude Code PreToolUse hook, matcher "Agent"; Codex
PreToolUse hook, matchers "spawn_agent" and
"collaborationspawn_agent"):
  Reads the tool-call JSON from stdin, decides allow/deny for
  the dispatched subagent, and prints a deny decision to
  stdout when it fires. Exits 0 in every case (both tools
  read a PreToolUse "deny" from JSON on stdout, not from the
  exit code).

Policy:
  The shared advisor policy checks eligibility before
  model selection. A denied consultation stops here even
  if its model is valid.

  Both tools deny custom-advisor dispatch when the shared HUD
  policy is off or cannot load, including calls from workers.

  Every agent-frontmatter file under ~/.claude/agents/*.md is
  the single source of truth for pins -- this hook carries no
  allowlist of its own, so it can never drift out of sync with
  the frontmatter.

  - PINNED subagent_type (frontmatter has `model:`): the
    dispatched tool_input.model must be absent or match the
    pin (aliases sonnet/opus/haiku/fable match any full model
    ID of that family, e.g. claude-sonnet-5).
    A present-but-mismatched model is denied -- the
    frontmatter outranks any skill or reference instructing a
    caller to override the pin, so such a doc is a conflict to
    surface rather than grounds to allow the dispatch.
    Only `model` is gated; `effort` is reported in the deny
    reason for context but never enforced, so overriding a
    pinned effort is legal.
  - PINNED WITH DECLARED OVERRIDES (frontmatter also has
    `allowedModelOverrides:`): the pin still binds when the
    caller names no model, but a model matching any listed
    family is allowed too. This is how an agent whose default
    tier fits most dispatches opts into a second tier for the
    minority that need it, without the escape hatch leaking to
    every other pinned agent. Declaring it in frontmatter
    keeps this hook free of an allowlist of its own -- the
    agent file stays the single source of truth.
  - UNPINNED subagent_type (no matching agent file, or a file
    without `model:`): tool_input.model must be present -- an
    omitted model on an unpinned type silently inherits the
    session's (possibly expensive) model, so it is denied.
    Any explicit model is accepted; the invoker decides --
    unless the file declares `deniedModels:` (see below),
    which still binds.
  - UNPINNED WITH DECLARED DENIALS (frontmatter has
    `deniedModels:` but no `model:`): the type stays otherwise
    unpinned -- any named model not on the list is accepted --
    but a model matching a listed family is denied.
    This is how a type whose whole point is inheriting the
    caller's model (general-purpose) can still rule out
    specific expensive/lower-precision tiers without becoming
    pinned to a single one. Same reasoning as
    `allowedModelOverrides:`: declaring it in frontmatter
    keeps this hook free of an allowlist of its own.
  - A DISPATCH WITH NO `subagent_type` AT ALL resolves to
    `general-purpose`, mirroring the Agent tool's own
    documented default ("omitting it starts a fresh agent --
    general-purpose by default"). It is not a fail-open case:
    treating it as unresolvable let a caller dodge every check
    below -- including `general-purpose`'s own `deniedModels:`
    -- just by leaving the field out, which defeats the ban
    rather than being neutral to it.
  - THE `fork` TYPE is exempt from all of the above. A
    conversation fork has no agent file to pin and always runs
    the main session's model, so the unpinned branch's
    rationale -- that an omitted model silently inherits the
    session tier -- never applied to it: inheriting IS a
    fork's contract.
    Denying it merely forced callers to name a model the
    harness then ignored.
    This is a narrow exception for one literal type, not a
    loosened threshold, so every other unpinned type still has
    to name its tier.

  ON CODEX: the model pin rules apply to the "spawn_agent"
  matcher. Both Codex spawn tool names require a fresh
  custom-advisor and deny it spawning itself. Bare spawn_agent
  covers both legacy and V2, so the call must explicitly use
  fork_turns="none" in V2 or fork_context=false in legacy.
  Codex flattens the collaboration namespace into the V2 tool
  name.
  - `agent_type` stands in for `subagent_type`, and `model`
    is an OpenAI model id.
  - An id counts as a Claude family when the agent renderer's
    MODEL_MAP (scripts/render-codex-agents.py) maps that
    family to it. The map is many-to-one, fable and opus
    sharing one id, so an id is allowed when any family it
    stands for is the pin or a declared override, and denied
    by `deniedModels:` only when every family it stands for
    is listed there.
  - A Codex-only agent (codex/agents/*.toml) has no .md, so
    the `model` line of its TOML under ~/.codex/agents is its
    pin.
  - A spawn with no `agent_type` is allowed: Codex then spawns
    its built-in default agent, by default forked from the
    whole parent history, which is the Codex counterpart of
    the fork exemption below. Codex's own spawn_agent schema
    tells the model to omit agent_type unless asked, so
    requiring a model there would deny Codex's normal spawn.

  Fail-closed when a dispatch dependency cannot load: the
  dispatch is denied with a reason naming that file and the
  install.sh link step that restores it. A broken
  ~/.claude/hooks or ~/.claude/scripts symlink would
  otherwise switch the pin guard off with no sign.
  When the adapter itself is what failed, the deny is
  printed in the PreToolUse JSON shape both tools read, the
  same one the adapter builds.

  Fail-open on anything else unexpected (malformed stdin,
  unreadable agents dir, unreadable agent file): exit 0 with
  no output, so a hook bug never bricks every subagent
  dispatch. A pinned type with a present-but-unparseable
  tool_input.model is NOT an "unexpected error" -- it is a
  normal mismatch, so it still denies (see PINNED case above).

Examples:
  # allowed (omitted model, pinned)
  echo '{"tool_name":"Agent","tool_input":'\
  '{"subagent_type":"reviewer"}}' \
    | check-subagent-dispatch-policy.py

  # denied (wrong model for the pin)
  echo '{"tool_name":"Agent","tool_input":'\
  '{"subagent_type":"reviewer","model":"haiku"}}' \
    | check-subagent-dispatch-policy.py

  # allowed (declared override tier)
  echo '{"tool_name":"Agent","tool_input":'\
  '{"subagent_type":"tdd-green-coder","model":"opus"}}' \
    | check-subagent-dispatch-policy.py

  # denied (unpinned, no model named)
  echo '{"tool_name":"Agent","tool_input":'\
  '{"subagent_type":"general-purpose"}}' \
    | check-subagent-dispatch-policy.py

  # allowed (opus is not on general-purpose's deniedModels)
  echo '{"tool_name":"Agent","tool_input":'\
  '{"subagent_type":"general-purpose","model":"opus"}}' \
    | check-subagent-dispatch-policy.py

  # allowed (sonnet is not denied)
  echo '{"tool_name":"Agent","tool_input":'\
  '{"subagent_type":"general-purpose","model":"sonnet"}}' \
    | check-subagent-dispatch-policy.py

  # allowed (no subagent_type resolves to general-purpose,
  # which allows opus)
  echo '{"tool_name":"Agent","tool_input":{"model":"opus"}}' \
    | check-subagent-dispatch-policy.py

  # allowed (a fork takes the session's model)
  echo '{"tool_name":"Agent","tool_input":'\
  '{"subagent_type":"fork"}}' \
    | check-subagent-dispatch-policy.py

  echo '{"turn_id":"t1","tool_name":"spawn_agent",'\
  '"tool_input":{"agent_type":"tdd-green-coder",'\
  '"model":"gpt-6.1-terra"}}' \
    | check-subagent-dispatch-policy.py
"""

import json
import re
import dataclasses
import importlib.util
import sys
from pathlib import Path
from typing import Callable

AGENTS_DIR = Path.home() / ".claude" / "agents"
CODEX_AGENTS_DIR = Path.home() / ".codex" / "agents"
HOOKS_DIR = Path(__file__).resolve().parent
VENDOR_ADAPTER_PATH = HOOKS_DIR / "lib" / "hook_vendor_adapter.py"
CODEX_AGENT_RENDERER_PATH = HOOKS_DIR.parent / "scripts" / "render-codex-agents.py"
ADVISOR_POLICY_PATH = HOOKS_DIR.parent / "scripts" / "advisor_policy.py"
CLAUDE_AGENT_TOOL = "Agent"
CODEX_SPAWN_TOOL = "spawn_agent"
CODEX_COLLABORATION_SPAWN_TOOL = "collaborationspawn_agent"
CODEX_SPAWN_TOOLS = (CODEX_SPAWN_TOOL, CODEX_COLLABORATION_SPAWN_TOOL)
CUSTOM_ADVISOR = "custom-advisor"
HARNESS_REVIEWER = "harness-reviewer"
FORK_SUBAGENT_TYPE = "fork"
MODEL_ALIASES = ("sonnet", "opus", "haiku", "fable")
DEFAULT_SUBAGENT_TYPE = "general-purpose"
FRONTMATTER_KEYS = (
    "name", "model", "effort", "allowedModelOverrides", "deniedModels",
    "allowedSubagents", "disallowedTools", "tools",
)
CODEX_AGENT_NAME_LINE = re.compile(r'^name\s*=\s*"([^"]*)"\s*$', re.MULTILINE)
CODEX_AGENT_MODEL_LINE = re.compile(r'^model\s*=\s*"([^"]*)"\s*$', re.MULTILINE)
LINK_FIX_HINT = (
    "A broken ~/.claude/hooks or ~/.claude/scripts symlink is the usual cause: "
    "re-run install.sh's link step for them "
    "(ln -sf ~/unix-utils/configs/agents-cli/hooks ~/.claude/ and "
    "ln -sf ~/unix-utils/configs/agents-cli/scripts ~/.claude/), "
    "then retry this dispatch."
)
CLAUDE_TIER_HINT = (
    "haiku = mechanical transforms, sonnet = compose under conventions, "
    "opus/fable = judgment"
)


def normalize_model(value):
    """Collapse a model alias or full model ID to its family
    alias.

    claude-sonnet-5, claude-3-5-sonnet-20241022, and "sonnet"
    all normalize to "sonnet" so a pin survives model-ID
    version bumps. A value with no recognized family name is
    returned lowercased and unchanged, so it still compares
    (and correctly fails to match) against a real pin.
    """
    if value is None:
        return None
    lowered = value.strip().lower()
    for alias in MODEL_ALIASES:
        if alias in lowered:
            return alias
    return lowered


def parse_model_list(value):
    """Normalize an `allowedModelOverrides:`/`deniedModels:`
    value into family aliases.

    Accepts both spellings the frontmatter can carry -- a
    comma-separated scalar (`opus` / `opus, fable`) and YAML's
    inline flow list (`[opus, fable]`) -- because the agent
    file is hand-edited and neither form is wrong there.
    An absent or empty key yields an empty tuple, which is
    what keeps every agent that never declares either key
    unaffected.
    """
    if not value:
        return ()
    entries = value.strip().strip("[]").split(",")
    aliases = [normalize_model(entry) for entry in entries if entry.strip()]
    return tuple(alias for alias in aliases if alias)


def parse_agent_frontmatter(path):
    """Naively extract the flat name:/model:/effort: keys
    between the --- delimiters.

    Only zero-indented `key: value` lines count, so nested
    block keys (e.g. a hooks: sub-block's `command: ...`) can
    never be mistaken for a top-level pin -- they're indented
    and this parser only matches line-start keys.
    """
    lines = path.read_text().splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = re.match(r"^(\w+):\s*(.*)$", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if key == "allowedSubagents" and key in fields:
            fields[key] = ""
        elif key in FRONTMATTER_KEYS and key not in fields:
            fields[key] = value
    return fields


def load_agent_pins():
    """Map every known subagent_type spelling to its
    {model, effort} pin (if any).

    Each agent file is indexed under both its frontmatter
    `name:` and its filename stem, so a dispatch can resolve
    either way. A subagent_type with no entry here is
    UNPINNED by definition -- there is no local agent file
    governing it.
    """
    pins = {}
    for md_file in AGENTS_DIR.glob("*.md"):
        fields = parse_agent_frontmatter(md_file)
        for key in (fields.get("name"), md_file.stem):
            if key:
                pins[key] = fields
    return pins


def load_codex_only_pins():
    """Map every Codex agent TOML's name and filename stem to
    its `model` line, an OpenAI model id.

    Agents without a shared Markdown model pin use their
    Codex TOML pin. A line regex is enough for these flat keys.
    """
    pins = {}
    for toml_file in CODEX_AGENTS_DIR.glob("*.toml"):
        text = toml_file.read_text()
        model_match = CODEX_AGENT_MODEL_LINE.search(text)
        if not model_match:
            continue
        name_match = CODEX_AGENT_NAME_LINE.search(text)
        for key in (name_match and name_match.group(1), toml_file.stem):
            if key:
                pins[key] = model_match.group(1)
    return pins


class DependencyLoadError(Exception):
    """A file the guard needs to decide a dispatch could not
    be loaded, so the dispatch must be denied."""


def load_module(name, path):
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"no module loader for {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as error:
        raise DependencyLoadError(
            f"check-subagent-dispatch-policy cannot check the dispatch policy: "
            f"loading {path} failed ({type(error).__name__}: {error}). "
            f"{LINK_FIX_HINT}"
        ) from error
    return module


def claude_model_families(model):
    return {normalize_model(model)}


def codex_model_family_reader(model_map):
    """Build the lookup from an OpenAI model id to the Claude
    families the agent renderer maps onto it.

    The map is many-to-one (fable and opus share one id), so
    an id yields a set. An id no family maps to yields itself,
    so it still compares equal to the same unmapped id and
    fails to match any family.
    """
    def families_of(model):
        model_id = model.strip().lower()
        families = {family for family, mapped in model_map.items() if mapped == model_id}
        return families or {model_id}

    return families_of


@dataclasses.dataclass(frozen=True)
class Dispatch:
    """One subagent dispatch, with its pin read for the
    calling tool's model names."""

    agent_type: str
    requested_model: str | None
    pinned_model: str | None
    pinned_effort: str
    pinned_families: frozenset
    allowed_overrides: tuple
    denied_models: tuple
    families_of: Callable[[str], set]
    tier_hint: str


def build_dispatch(agent_type, requested_model, pin, families_of, tier_hint):
    pin = pin or {}
    pinned_model = pin.get("model") or None
    return Dispatch(
        agent_type=agent_type,
        requested_model=requested_model,
        pinned_model=pinned_model,
        pinned_effort=pin.get("effort", "inherited"),
        pinned_families=frozenset({normalize_model(pinned_model)} if pinned_model else ()),
        allowed_overrides=parse_model_list(pin.get("allowedModelOverrides")),
        denied_models=parse_model_list(pin.get("deniedModels")),
        families_of=families_of,
        tier_hint=tier_hint,
    )


def read_claude_dispatch(tool_input):
    subagent_type = tool_input.get("subagent_type") or DEFAULT_SUBAGENT_TYPE
    if subagent_type == FORK_SUBAGENT_TYPE:
        # A fork inherits the main session's model, so there
        # is no tier here to get wrong, and no agent file to
        # read one from. Checked before the pins load, since
        # "fork" never resolves.
        return None
    return build_dispatch(
        subagent_type,
        tool_input.get("model") or None,
        load_agent_pins().get(subagent_type),
        claude_model_families,
        CLAUDE_TIER_HINT,
    )


def read_codex_dispatch(tool_input):
    agent_type = (tool_input.get("agent_type") or "").strip()
    if not agent_type:
        # Codex then spawns its built-in default agent, by
        # default forked from the whole parent history: the
        # Codex counterpart of a Claude fork, with no agent
        # file to pin.
        return None
    model_map = load_module("render_codex_agents", CODEX_AGENT_RENDERER_PATH).MODEL_MAP
    families_of = codex_model_family_reader(model_map)
    dispatch = build_dispatch(
        agent_type,
        tool_input.get("model") or None,
        load_agent_pins().get(agent_type),
        families_of,
        f"{model_map['haiku']} = mechanical transforms, "
        f"{model_map['sonnet']} = compose under conventions, "
        f"{model_map['opus']} = judgment",
    )
    codex_only_model = None if dispatch.pinned_model else load_codex_only_pins().get(agent_type)
    if codex_only_model:
        dispatch = dataclasses.replace(
            dispatch,
            pinned_model=codex_only_model,
            pinned_families=frozenset(families_of(codex_only_model)),
        )
    return dispatch


def find_pin_denial(dispatch):
    if dispatch.requested_model is None:
        return None  # allow: omitted model takes the pin
    requested_families = dispatch.families_of(dispatch.requested_model)
    legal_families = dispatch.pinned_families | set(dispatch.allowed_overrides)
    if requested_families & legal_families:
        # allow: the model matches the pin, or a tier the
        # agent file declares as a legal override
        return None
    allowed_overrides = dispatch.allowed_overrides
    override_note = (
        f"It declares allowedModelOverrides={','.join(allowed_overrides)}, "
        f"and the model you named is not among them. "
        if allowed_overrides
        else ""
    )
    return (
        f"subagent '{dispatch.agent_type}' is pinned to model={dispatch.pinned_model} "
        f"(effort={dispatch.pinned_effort}, which this guard does not gate - "
        f"override effort freely). {override_note}That frontmatter is the "
        f"only place a model tier is decided, so it outranks any skill or "
        f"reference telling you to override the pin. Either omit the model "
        f"param and take the pin, or dispatch a different agent type when "
        f"you need another tier. If a doc told you to override, that is a "
        f"real conflict, not your misreading - surface it so the pin or "
        f"the doc gets changed, and do not retry this dispatch."
    )


def find_unpinned_denial(dispatch):
    if dispatch.requested_model is None:
        return (
            f"agent type '{dispatch.agent_type}' has no frontmatter model pin - "
            f"name a model explicitly ({dispatch.tier_hint}); "
            f"an omitted model silently inherits the session's expensive tier."
        )
    requested_families = dispatch.families_of(dispatch.requested_model)
    if not requested_families <= set(dispatch.denied_models):
        # allow: some tier the model can stand for is not
        # denied - the invoker decides
        return None
    return (
        f"agent type '{dispatch.agent_type}' declares deniedModels="
        f"{','.join(dispatch.denied_models)}, and the model you named is one of "
        f"them. That frontmatter is the only place this is decided, so "
        f"it outranks any skill or reference telling you to use that "
        f"tier here. Dispatch a different, pinned agent type that "
        f"legitimately needs that tier instead of forcing it through "
        f"this one. If a doc told you to do this, that is a real "
        f"conflict, not your misreading - surface it so the doc or the "
        f"ban gets changed, and do not retry this dispatch."
    )


DISPATCH_READERS = {
    CLAUDE_AGENT_TOOL: read_claude_dispatch,
    CODEX_SPAWN_TOOL: read_codex_dispatch,
}


def starts_fresh(payload):
    tool_input = payload["tool_input"]
    if "fork_context" in tool_input:
        return (
            payload["tool_name"] == CODEX_SPAWN_TOOL
            and tool_input["fork_context"] is False
            and "fork_turns" not in tool_input
        )
    turns = tool_input.get("fork_turns")
    return isinstance(turns, str) and turns.strip().lower() == "none"


def find_advisor_denial(codex_caller):
    policy = load_module("advisor_policy", ADVISOR_POLICY_PATH)
    if not callable(getattr(policy, "dispatch_denial", None)):
        raise DependencyLoadError(f"Cannot check advisor eligibility with {ADVISOR_POLICY_PATH}.")
    return policy.dispatch_denial(codex_caller)


def child_denial(*, caller, target):
    if not caller:
        return None
    try:
        pins = load_agent_pins()
    except (OSError, UnicodeError):
        return f"Cannot verify child permissions for {caller}."
    parent = pins.get(caller, {})
    if parent.get("name", caller) != caller or pins.get(target, {}).get("name", target) != target:
        return f"Use current agent names for {caller} and {target}."
    blocked = {name.strip() for name in parent.get("disallowedTools", "").split(",")}
    tools = {name.strip() for name in parent.get("tools", "Agent").split(",")}
    if "Agent" in blocked or "Agent" not in tools:
        return f"{caller} cannot delegate through Agent."
    if "allowedSubagents" in parent:
        children = [name.strip() for name in parent["allowedSubagents"].split(",")]
        if "" in children or target not in children:
            return f"{caller} must declare {target!r} in allowedSubagents."
    return None


def find_role_denial(payload):
    caller = payload.get("agent_type")
    if caller == HARNESS_REVIEWER:
        return f"{HARNESS_REVIEWER} cannot delegate a review or spawn another agent."
    is_codex_spawn = payload["tool_name"] in CODEX_SPAWN_TOOLS
    tool_input = payload.get("tool_input") or {}
    target_key = "agent_type" if is_codex_spawn else "subagent_type"
    target = (tool_input.get(target_key) or "").strip()
    denial = child_denial(caller=caller, target=target)
    if denial:
        return denial
    if target == CUSTOM_ADVISOR:
        denial = find_advisor_denial(caller if is_codex_spawn else None)
        if denial:
            return denial
    if is_codex_spawn and target in (CUSTOM_ADVISOR, HARNESS_REVIEWER):
        if not starts_fresh(payload):
            return (
                f'{target} needs a fresh context. Retry with fork_turns="none", '
                "or fork_context=false on the legacy tool."
            )
    return None


def find_dispatch_denial(read_dispatch, tool_input):
    dispatch = read_dispatch(tool_input)
    if dispatch is None:
        return None
    find_denial = find_pin_denial if dispatch.pinned_families else find_unpinned_denial
    return find_denial(dispatch)


def deny_without_adapter(reason):
    # The adapter is what failed to load, so this prints the
    # deny shape its HookCall.answer builds for both tools.
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))


PRIVILEGED_ACTIONS = ("race", "lateral", "publish")
LAUNCH_FIELDS = {"id", "action", "authorized", "capacity", "writes", "writes_allowed"}
SCOPE_FIELDS = {"paused", "assignments", "observed", "launch", "permissions"}


def validate_launch(launch, permissions, assignments):
    if not isinstance(launch, dict):
        raise ValueError("Supply a launch object")
    if launch.keys() - LAUNCH_FIELDS:
        raise ValueError(f"Unknown launch fields {launch.keys() - LAUNCH_FIELDS}")
    worker = launch.get("id")
    if not isinstance(worker, str) or not worker.strip():
        raise ValueError("Supply a nonempty launch ID")
    if worker in assignments:
        raise ValueError(f"{worker} needs a fresh launch ID")
    if launch.get("action") not in ("work", *PRIVILEGED_ACTIONS):
        raise ValueError(f"{worker} needs a recognized action")
    for field in ("authorized", "writes", "writes_allowed"):
        if not isinstance(launch.get(field), bool):
            raise ValueError(f"{worker} requires a boolean for {field}")
    capacity = launch.get("capacity")
    if capacity is not None and not isinstance(capacity, bool):
        raise ValueError(f"{worker} requires boolean or null capacity")
    if not isinstance(permissions, list) or any(action not in PRIVILEGED_ACTIONS for action in permissions):
        raise ValueError(f"{worker} permissions must list actions from {PRIVILEGED_ACTIONS}")


def launch_holds(launch, permissions):
    reasons = []
    action = launch["action"]
    if action in PRIVILEGED_ACTIONS and action not in permissions:
        reasons.append(f"{action} needs explicit permission")
    if not launch["authorized"]:
        reasons.append("authorization required")
    if not launch.get("capacity"):
        reasons.append("confirm available capacity")
    if launch["writes"] and not launch["writes_allowed"]:
        reasons.append("writes prohibited")
    return [f"{launch['id']}: {reason}" for reason in reasons]


OBSERVED_STATES = ("verified", "running", "stopped", "unconfirmed", "failed_launch", "missing_evidence")


def unique_scope_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"Duplicate field {key!r}")
        fields[key] = value
    return fields


def validate_assignments(assignments, observed):
    if not isinstance(assignments, list) or not isinstance(observed, dict):
        raise ValueError("Supply an assignments list and an observed object")
    recorded = set()
    for assignment in assignments:
        if not isinstance(assignment, str) or not assignment.strip():
            raise ValueError("Every assignment needs a nonempty string ID")
        if assignment in recorded:
            raise ValueError(f"Duplicate assignment {assignment}")
        recorded.add(assignment)
    for assignment, state in observed.items():
        if assignment not in recorded:
            raise ValueError(f"Unknown assignment {assignment}")
        if state not in OBSERVED_STATES:
            raise ValueError(f"Unknown state for {assignment}. Expected one of {OBSERVED_STATES}")
    return assignments, observed


def dispatch_holds(scope, assignments, observed):
    if "launch" in scope:
        launch = scope["launch"]
        permissions = scope.get("permissions", [])
        validate_launch(launch, permissions, assignments)
        holds = launch_holds(launch, permissions)
        if scope["paused"]:
            holds.append(f"{launch['id']}: dispatch paused")
        return holds
    if "permissions" in scope:
        raise ValueError("Supply a launch for permission checks")
    if scope["paused"]:
        return ["Dispatch paused"]
    if not assignments:
        raise ValueError("Supply assignments for verification")
    if any(observed.get(key) != "verified" for key in assignments):
        return ["Every assignment needs verified evidence"]
    return []


def scope_holds(scope):
    if not isinstance(scope, dict) or not isinstance(scope.get("paused"), bool):
        raise ValueError("Supply a scope object with a boolean paused field")
    if scope.keys() - SCOPE_FIELDS:
        raise ValueError(f"Unknown scope fields {scope.keys() - SCOPE_FIELDS}")
    assignments, observed = validate_assignments(scope.get("assignments"), scope.get("observed"))
    holds = dispatch_holds(scope, assignments, observed)
    if holds:
        holds.extend(f"{key}: {observed.get(key, 'missing')}" for key in assignments)
    return holds


def check_scope():
    try:
        scope = json.load(sys.stdin, object_pairs_hook=unique_scope_fields)
        holds = scope_holds(scope)
    except (ValueError, RecursionError) as error:
        print(f"Invalid dispatch scope: {error}", file=sys.stderr)
        return 2
    if holds:
        print("\n".join(holds), file=sys.stderr)
        return 1
    return 0


def main():
    try:
        payload = json.load(sys.stdin)
        tool_name = payload.get("tool_name")
        read_dispatch = DISPATCH_READERS.get(tool_name)
    except Exception:
        return  # fail open: malformed stdin
    if read_dispatch is None and tool_name not in CODEX_SPAWN_TOOLS:
        return  # not our matcher's concern; allow silently
    try:
        adapter = load_module("hook_vendor_adapter", VENDOR_ADAPTER_PATH)
    except DependencyLoadError as error:
        deny_without_adapter(str(error))
        return
    call = adapter.hook_call_of(payload)
    try:
        tool_input = payload.get("tool_input") or {}
        reason = find_role_denial(payload)
        if reason is None and read_dispatch is not None:
            reason = find_dispatch_denial(read_dispatch, tool_input)
    except DependencyLoadError as error:
        reason = str(error)
    except Exception:
        # fail open: unreadable agents dir or agent file
        return
    if reason:
        print(json.dumps(call.answer(adapter.DECISION_DENY, reason)))


def check_operations(action):
    path = HOOKS_DIR.parent / "lib/review/scripts/agent_operations.py"
    try:
        operations = load_module("agent_operations", path)
        request = json.load(sys.stdin, object_pairs_hook=unique_scope_fields)
        result = operations.check_request(action=action, request=request)
    except (DependencyLoadError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as error:
        print(f"Invalid operation request: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 1 if result == "deny" else 0


def print_help():
    print("Run without arguments as a PreToolUse hook or use --check-scope with JSON on stdin. "
          "Supply paused, assignments and observed. Add launch and permissions to check a proposed launch. "
          "Use --check-operation before dispatch and --operation-costs for itemized billing. "
          "Exit 0 when ready, 1 for holds or 2 for invalid input. See stderr for details.")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        main()
    elif args == ["--help"]:
        print_help()
    elif args == ["--check-scope"]:
        sys.exit(check_scope())
    elif args in (["--check-operation"], ["--operation-costs"]):
        sys.exit(check_operations(args[0]))
    else:
        print("Use --help for supported dispatch checks.", file=sys.stderr)
        sys.exit(2)
