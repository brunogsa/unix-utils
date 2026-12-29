import json
from pathlib import Path


PRIORITY = ("existing", "focused", "regression", "temporary", "expensive")
PLAN_FIELDS = {"id", "revision", "exception", "gap", *PRIORITY}


def require_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Repair plan requires nonblank {field}.")


def validate_command(kind, command):
    if not isinstance(command, list) or not command:
        raise ValueError(f"Repair candidate {kind} requires a nonempty argument list.")
    for argument in command:
        if not isinstance(argument, str) or "\0" in argument:
            raise ValueError(f"Repair candidate {kind} requires string arguments without NUL.")
    require_text(value=command[0], field=f"{kind} executable")


def require_justification(plan, kind):
    if kind == "temporary":
        require_text(value=plan.get("exception"), field="exception")
    if kind == "expensive":
        gap = plan.get("gap")
        if not isinstance(gap, dict):
            raise ValueError("Expensive repair requires a gap object.")
        require_text(value=gap.get("unproved"), field="gap.unproved")
        require_text(value=gap.get("reason"), field="gap.reason")


def choose_repair(plan_path: Path, finding_id: str, revision: str) -> dict:
    require_text(value=finding_id, field="finding ID")
    require_text(value=revision, field="revision")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or plan.keys() - PLAN_FIELDS:
        raise ValueError("Repair plan must be an object with recognized fields.")
    if plan.get("id") != finding_id or plan.get("revision") != revision:
        raise ValueError(f"Repair plan must match finding {finding_id} at {revision}.")

    candidates = [kind for kind in PRIORITY if kind in plan]
    if not candidates:
        raise ValueError(f"Finding {finding_id} needs a reliable repair check.")
    for kind in candidates:
        validate_command(kind=kind, command=plan[kind])
    selected = candidates[0]
    require_justification(plan=plan, kind=selected)
    return {"kind": selected, "argv": plan[selected]}
