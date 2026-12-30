import math
import re
from collections import defaultdict
from pathlib import Path


REQUIRED_LIMITS = frozenset({"mode", "target", "model", "effort", "tools", "children"})
EXACT_FIELDS = ("role", "operation", "mode", "target", "model", "effort")
CLIENTS = ("claude", "codex")
AGENTS = Path(__file__).resolve().parents[3] / "agents"


def _is_name(value):
    return isinstance(value, str) and bool(value.strip())


def _is_name_list(values):
    return isinstance(values, list) and all(map(_is_name, values))


def _matches(*, policy, call):
    if not isinstance(policy, dict) or policy.keys() != call.keys():
        return False
    for field in EXACT_FIELDS:
        if not _is_name(call[field]) or call[field] != policy[field]:
            return False
    for field in ("tools", "children"):
        if not _is_name_list(call[field]) or not _is_name_list(policy[field]):
            return False
        if not set(call[field]).issubset(policy[field]):
            return False
    return True


def _current_children(role):
    if not isinstance(role, str) or not re.fullmatch(r"[\w-]+", role):
        return None
    source = AGENTS / f"{role}.md"
    if not source.is_file():
        return None
    header, end, _ = source.read_text().partition("\n---\n")
    if not end or f"name: {role}" not in header.splitlines():
        return None
    grants = re.findall(r"^allowedSubagents:[ \t]*(.*)$", header, re.MULTILINE)
    if len(grants) != 1:
        return set()
    return {child.strip() for child in grants[0].split(",")}


def _current_assignment(call):
    allowed = _current_children(call["role"])
    children = call["children"]
    if allowed is None or not _is_name_list(children):
        return False
    return all(child in allowed and _current_children(child) is not None for child in children)


def authorize_operation(client: str, policies: list[dict], call: dict, enforceable: frozenset[str]) -> str:
    if client not in CLIENTS or not REQUIRED_LIMITS.issubset(enforceable):
        return "deny"
    if not isinstance(call, dict) or call.keys() != REQUIRED_LIMITS | {"role", "operation"}:
        return "deny"
    if not _current_assignment(call):
        return "deny"
    if isinstance(policies, list) and any(_matches(policy=policy, call=call) for policy in policies):
        return "dispatch"
    return "deny"


def _calls_by_id(calls):
    if not isinstance(calls, list) or not calls:
        raise ValueError("Supply the dispatched calls")
    indexed = {}
    for call in calls:
        if not isinstance(call, dict) or call.get("client") not in CLIENTS:
            raise ValueError("Every call needs a supported client")
        if not all(_is_name(call.get(key)) for key in ("call_id", "role", "operation")):
            raise ValueError("Every call needs an ID, role and operation")
        call_id = call["call_id"]
        if call_id in indexed:
            raise ValueError(f"Duplicate call ID {call_id}")
        indexed[call_id] = call
    return indexed


def _usd(amount):
    if type(amount) not in (int, float) or amount < 0 or not math.isfinite(amount):
        raise ValueError(f"Expected a finite nonnegative USD amount, received {amount!r}")
    return amount


def operation_costs(calls: list[dict], report: dict) -> dict[str, float]:
    indexed = _calls_by_id(calls)
    costs = report.get("calls_usd") if isinstance(report, dict) else None
    if not isinstance(costs, dict) or costs.keys() != indexed.keys():
        raise ValueError("Supply one cost for each dispatched call ID")
    amounts = defaultdict(list)
    for call_id, call in indexed.items():
        amounts[call["operation"]].append(_usd(costs[call_id]))
    totals = {operation: math.fsum(values) for operation, values in amounts.items()}
    if "total_usd" in report and not math.isclose(math.fsum(totals.values()), _usd(report["total_usd"])):
        raise ValueError("The total must equal the sum of call costs")
    return totals


def check_request(*, action, request):
    if not isinstance(request, dict):
        raise ValueError("Supply a JSON object")
    if action == "--check-operation":
        limits = request["enforceable"]
        if not _is_name_list(limits):
            raise ValueError("List the limits the client can enforce")
        return authorize_operation(
            client=request["client"], policies=request["policies"], call=request["call"], enforceable=frozenset(limits)
        )
    calls, report = request["calls"], request["report"]
    totals = operation_costs(calls=calls, report=report)
    itemized = [dict(call, usd=report["calls_usd"][call["call_id"]]) for call in calls]
    return {"calls": itemized, "operations_usd": totals}
