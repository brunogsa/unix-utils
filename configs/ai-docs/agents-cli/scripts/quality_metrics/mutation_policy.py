import json
import math
import os
import stat
import time
from pathlib import Path
from types import SimpleNamespace

from quality_metrics.mutation_run import _changed_ranges, JAVASCRIPT_LANGUAGES, PYTHON_LANGUAGES
from quality_metrics.tools import ToolError
from quality_metrics.touched import _git


RISK_BUDGETS = {"Medium": 240, "High": 480}


def pinned_refs(revisions):
    return {key: _git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()
            for key, ref in zip(("base", "head"), revisions)}


def candidate_ranges(declaration, touched_by_file, changed_files):
    changed = _changed_ranges(SimpleNamespace(declaration=declaration), Path.cwd(),
                              touched_by_file, changed_files, JAVASCRIPT_LANGUAGES + PYTHON_LANGUAGES)
    return [{"file": path, "ranges": ranges} for path, ranges in sorted(changed.items()) if ranges]


def read_private_json(filename, checkout, refs):
    path = Path(filename)
    if not path.is_absolute() or path.resolve().is_relative_to(checkout.resolve()):
        raise ToolError(f"{filename}: expected an absolute private JSON file outside the checkout")
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
            info = os.fstat(stream.fileno())
            is_private = stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077
            if not is_private:
                raise ToolError(f"{filename}: expected an owner-only regular file")
            document = json.load(stream)
    except (OSError, ValueError) as error:
        raise ToolError(f"{filename}: cannot read private JSON: {error}") from error
    if not isinstance(document, dict) or any(document.get(key) != value for key, value in refs.items()):
        raise ToolError(f"{filename}: base and head must match the reviewed SHAs")
    return document


def _ranking(filename, checkout, refs, candidates):
    if not filename and not candidates:
        return []
    if not filename:
        raise ToolError("--mutation-ranking is required for the eligible mutation files")
    records = read_private_json(filename, checkout, refs).get("files")
    if not isinstance(records, list):
        raise ToolError("mutation ranking files must be a list")
    for row in records:
        is_valid = (isinstance(row, dict) and isinstance(row.get("file"), str)
                    and isinstance(row.get("reason"), str) and bool(row["reason"].strip()))
        if not is_valid:
            raise ToolError("each mutation ranking entry requires a file and nonempty reason")
    files = [row["file"] for row in records]
    if sorted(files) != sorted(row["file"] for row in candidates):
        raise ToolError("mutation ranking must contain each eligible file exactly once")
    return [{"file": row["file"], "reason": row["reason"]} for row in records]


def _risk_budget(decision, override):
    if decision["risk"] == "Low":
        return None
    limit = RISK_BUDGETS[decision["risk"]]
    if override is None:
        return limit
    if not math.isfinite(override) or not 0 < override <= limit:
        raise ToolError(f"--mutation-budget must be positive, finite and no greater than {limit}")
    return override


def gate_policy(options, checkout, refs, candidates):
    inputs = {**refs, "checkout": str(checkout.resolve()),
              "scope": "source-only" if options.source_only else "full",
              "decision": None, "ranking": [], "budget_seconds": None}
    if not options.gate_decision:
        return inputs, "no gate decision", None
    decision = read_private_json(options.gate_decision, checkout, refs)
    if decision.get("checkout") != inputs["checkout"] or decision.get("scope") != inputs["scope"]:
        raise ToolError("gate decision checkout and scope must match the original checkout and measurement scope")
    if type(decision.get("trusted")) is not bool:
        raise ToolError("gate decision trusted must be a boolean")
    inputs["decision"] = {key: decision.get(key) for key in ("trusted", "risk", "assessment")}
    if not decision["trusted"]:
        return inputs, "untrusted gate decision", None
    if decision.get("assessment") != "confirmed" or decision.get("risk") not in ("Low", *RISK_BUDGETS):
        raise ToolError("trusted gate decision requires a confirmed assessment and valid risk; retry the gate")
    budget = _risk_budget(decision, options.mutation_budget)
    if budget is None or not options.mutation:
        return inputs, "Low risk" if budget is None else "mutation not requested", None
    deadline = time.monotonic() + budget
    inputs["budget_seconds"] = budget
    inputs["ranking"] = _ranking(options.mutation_ranking, checkout, refs, candidates)
    return inputs, None if candidates else "no eligible mutation files", deadline
