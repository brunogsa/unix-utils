import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "check-subagent-dispatch-policy.py"
sys.path.insert(0, str(SCRIPT.parent.parent / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli


def check_scope(scope):
    return run_python_cli(SCRIPT, "--check-scope", stdin=json.dumps(scope))


HARNESS = SCRIPT.parents[1]
OPERATIONS = HARNESS / "skills/agent-standards/references/operations.md"


def test_documented_operation_check_refuses_the_same_call_without_target_enforcement():
    example = json.loads(OPERATIONS.read_text().split("```json\n")[1].split("```")[0])
    allowed = run_python_cli(SCRIPT, "--check-operation", stdin=json.dumps(example))
    assert allowed.returncode == 0, allowed.stderr
    assert json.loads(allowed.stdout) == "dispatch"
    example["enforceable"].remove("target")
    refused = run_python_cli(SCRIPT, "--check-operation", stdin=json.dumps(example))
    assert refused.returncode == 1, refused.stderr
    assert json.loads(refused.stdout) == "deny"


def test_documented_verification_itemizes_both_clients_and_rejects_the_total_alone():
    example = json.loads(OPERATIONS.read_text().split("```json\n")[2].split("```")[0])
    result = run_python_cli(SCRIPT, "--operation-costs", stdin=json.dumps(example))
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "calls": [
            {"call_id": "cart", "client": "claude", "role": "reviewer", "operation": "inspect", "usd": 0.125},
            {"call_id": "billing", "client": "codex", "role": "reviewer", "operation": "inspect", "usd": 0.25},
        ],
        "operations_usd": {"inspect": 0.375},
    }
    del example["report"]["calls_usd"]
    rejected = run_python_cli(SCRIPT, "--operation-costs", stdin=json.dumps(example))
    assert rejected.returncode == 2
    assert "call" in rejected.stderr


@pytest.mark.parametrize("arguments", [
    pytest.param(["--unknown"], id="unknown-option"),
    pytest.param(["--check-scop"], id="abbreviated-scope-option"),
    pytest.param(["--check-scope", "extra"], id="extra-scope-argument"),
    pytest.param(["--help", "extra"], id="extra-help-argument"),
])
def test_invalid_arguments_are_rejected_even_with_a_verified_scope(arguments):
    scope = {"paused": False, "assignments": ["editor"], "observed": {"editor": "verified"}}

    result = run_python_cli(SCRIPT, *arguments, stdin=json.dumps(scope))

    assert result.returncode == 2
    assert result.stderr.strip()
    assert "Traceback" not in result.stderr


def test_help_explains_the_automatic_hook_and_how_to_supply_a_scope():
    result = run_python_cli(SCRIPT, "--help")

    assert result.returncode == 0
    assert "PreToolUse" in result.stdout
    assert "--check-scope" in result.stdout
    assert "JSON" in result.stdout
    assert "stdin" in result.stdout


def test_pause_holds_integration_before_the_first_worker_launches():
    result = check_scope({"paused": True, "assignments": [], "observed": {}})

    assert result.returncode == 1
    assert "paus" in result.stderr.lower()


def test_pause_before_the_first_worker_launch_rejects_permissions_without_a_launch():
    result = check_scope({"paused": True, "assignments": [], "observed": {}, "permissions": ["race"]})

    assert result.returncode == 2
    assert result.stderr.strip()


def test_account_for_every_assignment_after_a_nested_pause():
    result = check_scope({
        "paused": True,
        "assignments": ["editor", "editor/tests", "editor/tests/linux", "docs", "audit", "review"],
        "observed": {
            "editor": "stopped",
            "editor/tests": "unconfirmed",
            "docs": "verified",
            "audit": "failed_launch",
            "review": "running",
        },
    })

    assert result.returncode == 1
    for assignment, state in [
        ("editor", "stopped"), ("editor/tests", "unconfirmed"), ("editor/tests/linux", "missing"),
        ("docs", "verified"), ("audit", "failed_launch"), ("review", "running"),
    ]:
        assert any(assignment in line and state in line for line in result.stderr.splitlines())


@pytest.mark.parametrize("state", ["stopped", "verified"])
def test_pause_holds_integration_even_after_every_assignment_finishes(state):
    result = check_scope({"paused": True, "assignments": ["docs"], "observed": {"docs": state}})

    assert result.returncode == 1
    assert "paus" in result.stderr.lower()


@pytest.mark.parametrize("state", ["failed_launch", "unconfirmed", "missing_evidence", "running", "stopped"])
def test_a_verified_parent_cannot_complete_an_unverified_child(state):
    result = check_scope({
        "paused": False,
        "assignments": ["editor", "editor/tests"],
        "observed": {"editor": "verified", "editor/tests": state},
    })

    assert result.returncode == 1
    assert "editor/tests" in result.stderr
    assert state in result.stderr


def test_a_missing_assignment_blocks_integration_even_when_its_parent_is_verified():
    result = check_scope({
        "paused": False,
        "assignments": ["editor", "editor/tests"],
        "observed": {"editor": "verified"},
    })

    assert result.returncode == 1
    assert "editor/tests" in result.stderr
    assert "missing" in result.stderr.lower()


@pytest.fixture
def policy(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("hooks.check-subagent-dispatch-policy", SCRIPT)
    assert spec is not None and spec.loader is not None
    policy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy)
    return policy


def test_a_missing_child_holds_integration_even_when_the_last_assignment_is_verified(policy):
    holds = policy.scope_holds({
        "paused": False,
        "assignments": ["editor/tests", "editor"],
        "observed": {"editor": "verified"},
    })

    assert "editor/tests: missing" in holds


@pytest.mark.parametrize("observed,state", [
    ({"editor": "verified"}, "missing"),
    ({"editor/tests": "unconfirmed", "editor": "verified"}, "unconfirmed"),
])
def test_the_cli_reports_an_unresolved_child_before_a_verified_parent(observed, state):
    result = check_scope({
        "paused": False,
        "assignments": ["editor/tests", "editor"],
        "observed": observed,
    })

    assert result.returncode == 1
    assert f"editor/tests: {state}" in result.stderr.splitlines()


@pytest.mark.parametrize("assignments", [["editor"], ["editor", "editor/tests"]])
def test_accepts_verified_work_when_active(assignments, policy, monkeypatch):
    scope = {
        "paused": False,
        "assignments": assignments,
        "observed": dict.fromkeys(reversed(assignments), "verified"),
    }

    result = check_scope(scope)
    assert result.returncode == 0

    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(scope)))
    assert policy.check_scope() == 0


def test_active_verification_rejects_race_permission_without_a_launch():
    result = check_scope({
        "paused": False,
        "assignments": ["editor"],
        "observed": {"editor": "verified"},
        "permissions": ["race"],
    })

    assert result.returncode == 2
    assert "launch for permission checks" in result.stderr


@pytest.mark.parametrize("source", ["", "{", "null", "[]", "{}"])
def test_rejects_empty_or_malformed_input(source):
    result = run_python_cli(SCRIPT, "--check-scope", stdin=source)

    assert result.returncode == 2
    assert result.stderr.strip()
    assert "Traceback" not in result.stderr


def test_rejects_conflicting_pause_fields_even_when_the_last_value_allows_integration():
    source = '{"paused":true,"paused":false,"assignments":["editor"],"observed":{"editor":"verified"}}'

    result = run_python_cli(SCRIPT, "--check-scope", stdin=source)

    assert result.returncode == 2
    assert "duplicate" in result.stderr.lower()
    assert "paused" in result.stderr


@pytest.mark.parametrize("changes", [
    {"extra": True},
    {"assignments": "editor", "observed": {}},
    {"observed": []},
    {"assignments": [], "observed": {}},
    {"assignments": ["editor", "editor"]},
    {"assignments": [" "], "observed": {" ": "verified"}},
    {"observed": {"editor": "verified", "unknown": "verified"}},
    {"observed": {"editor": "done"}},
    {"paused": "false"},
    {"launch": None},
])
def test_rejects_ambiguous_assignment_records(changes):
    scope = {"paused": False, "assignments": ["editor"], "observed": {"editor": "verified"}}

    result = check_scope({**scope, **changes})

    assert result.returncode == 2
    assert result.stderr.strip()


@pytest.fixture
def first_launch():
    return {
        "paused": False,
        "assignments": [],
        "observed": {},
        "launch": {
            "id": "docs", "action": "work", "authorized": True,
            "capacity": True, "writes": False, "writes_allowed": False,
        },
    }


def test_reject_an_implicit_race_and_preserve_unconfirmed_stops(first_launch):
    first_launch["assignments"] = ["editor", "editor/tests"]
    first_launch["observed"] = {"editor": "stopped", "editor/tests": "unconfirmed"}
    first_launch["launch"]["action"] = "race"

    result = check_scope(first_launch)

    assert result.returncode == 1
    assert "docs" in result.stderr
    assert "race" in result.stderr
    assert "editor/tests" in result.stderr
    assert "unconfirmed" in result.stderr


@pytest.mark.parametrize("action,other_permission", [
    ("race", "publish"), ("publish", "lateral"), ("lateral", "race"),
])
def test_requires_permission_specific_to_the_requested_action(first_launch, action, other_permission):
    first_launch["launch"]["action"] = action
    first_launch["permissions"] = [other_permission]

    result = check_scope(first_launch)

    assert result.returncode == 1
    assert "docs" in result.stderr
    assert action in result.stderr


@pytest.mark.parametrize("permissions", ["race", ["race", "unknown"]])
def test_rejects_malformed_grants_even_when_they_contain_the_requested_action(first_launch, permissions):
    first_launch["launch"]["action"] = "race"
    first_launch["permissions"] = permissions

    result = check_scope(first_launch)

    assert result.returncode == 2
    assert "permission" in result.stderr.lower()


@pytest.mark.parametrize("action", ["race", "lateral", "publish"])
def test_allows_an_explicitly_permitted_action_with_capacity(first_launch, action):
    first_launch["launch"]["action"] = action
    first_launch["permissions"] = [action]

    result = check_scope(first_launch)

    assert result.returncode == 0


@pytest.mark.parametrize("action,permissions", [("work", []), ("publish", ["publish"])])
@pytest.mark.parametrize("changes,reason", [
    ({"capacity": False}, "capacity"),
    ({"capacity": None}, "capacity"),
    ({"authorized": False}, "authoriz"),
    ({"writes": True}, "writ"),
])
def test_reports_why_the_proposed_launch_must_wait(first_launch, action, permissions, changes, reason):
    first_launch["launch"].update(changes, action=action)
    first_launch["permissions"] = permissions

    result = check_scope(first_launch)

    assert result.returncode == 1
    assert "docs" in result.stderr
    assert reason in result.stderr.lower()


def test_withholds_launch_when_capacity_is_missing(first_launch):
    del first_launch["launch"]["capacity"]

    result = check_scope(first_launch)

    assert result.returncode == 1
    assert "docs" in result.stderr
    assert "capacity" in result.stderr.lower()


@pytest.mark.parametrize("changes", [
    {"extra": True}, {"id": " "},
    {"capacity": "yes"}, {"authorized": "yes"}, {"writes": "false"},
    {"writes": True, "writes_allowed": "false"}, {"action": "unknown"},
])
def test_rejects_a_malformed_launch(first_launch, changes):
    first_launch["launch"].update(changes)

    result = check_scope(first_launch)

    assert result.returncode == 2
    assert result.stderr.strip()


@pytest.mark.parametrize("field", ["authorized", "writes", "writes_allowed"])
def test_rejects_incomplete_launch_authority(first_launch, field):
    first_launch["launch"].update(writes=True, writes_allowed=True)
    del first_launch["launch"][field]

    result = check_scope(first_launch)

    assert result.returncode == 2
    assert field in result.stderr.split()


def test_a_launch_cannot_reuse_an_existing_assignment_id(first_launch):
    first_launch["assignments"] = ["docs"]
    first_launch["observed"] = {"docs": "verified"}

    result = check_scope(first_launch)

    assert result.returncode == 2
    assert "docs" in result.stderr


def test_pause_blocks_even_an_authorized_write(first_launch):
    first_launch["paused"] = True
    first_launch["launch"].update(writes=True, writes_allowed=True)

    result = check_scope(first_launch)

    assert result.returncode == 1
    assert "docs" in result.stderr
    assert "paus" in result.stderr.lower()


@pytest.mark.parametrize("observed", [{}, {"spec": "verified", "tests": "running", "audit": "failed_launch"}])
def test_safe_independent_work_can_start_before_other_results_are_ready(first_launch, observed):
    first_launch["assignments"] = list(observed)
    first_launch["observed"] = observed
    first_launch["launch"].update(writes=True, writes_allowed=True)

    result = check_scope(first_launch)

    assert result.returncode == 0
