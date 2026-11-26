"""Counts the timeouts of a repo's own test run, per session,
repo and base, so a timeout that repeats can raise a tooling
ask.

Each measuring run gives the repo test run one try, so the
second timeout only shows on a later run: the count must
outlive the process. It lives in its own file beside the
session tool map, since rebuilding a tool map entry keeps only
its deferrals.
"""

import json
from pathlib import Path

from quality_metrics.atomic_write import write_text_atomically
from quality_metrics.tool_map import _locked_map, tool_map_key

# The timeout count at which the repo test run raises an ask:
# one timeout can be a busy machine, a second one is a budget
# the run does not fit.
TIMEOUTS_BEFORE_ASK = 2


def repo_test_timeouts_path(session_id, map_dir):
    return Path(map_dir) / f"quality-metrics-timeouts_{session_id}.json"


def count_repo_test_timeout(tool_map, tool):
    """How many times the repo `tool`'s test run timed out for
    the tool map's repo and base, this timeout included."""
    path = repo_test_timeouts_path(tool_map.session_id, tool_map.map_dir)
    key = tool_map_key(tool_map.repo, tool_map.base_sha)
    with _locked_map(path):
        counts = json.loads(path.read_text()) if path.exists() else {}
        timeouts_by_tool = counts.setdefault(key, {})
        timeouts_by_tool[tool] = timeouts_by_tool.get(tool, 0) + 1
        write_text_atomically(path, json.dumps(counts), temp_prefix=path.name)
    return timeouts_by_tool[tool]


def repeated_timeout_reason(tool, budget_seconds, spec_count):
    """The ask's reason: the timeout, its budget and the specs
    the run held, when they are known."""
    specs = "an unknown number of specs" if spec_count is None else f"{spec_count} specs"
    return f"repo {tool} coverage run timed out twice at its {budget_seconds}s budget, running {specs}"
