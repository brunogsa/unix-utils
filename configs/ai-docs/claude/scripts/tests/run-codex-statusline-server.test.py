"""Blackbox tests for run-codex-statusline-server.py.

The script is a stdio MCP server that Codex's status-line
provider calls. These tests speak JSON-RPC to it over a pipe,
as Codex does, and read the widget row it returns.

Usage:
  ./run-tests.py <this file>
"""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "run-codex-statusline-server.py"
STATE_META_KEY = "com.openai/codex-statusline-state"
STATUSLINE_URI = "ui://harness/statusline"

# Weekly usage leads, then the rest in ccstatusline's order.
WIDGET_LABELS = [
    "weekly",
    "weekly-reset",
    "5h",
    "5h-reset",
    "tier",
    "model",
    "effort",
    "advisor",
    "context-length",
    "context-percentage",
    "session-cost",
    "subagent-cost",
    "duration",
    "spend-limit",
    "extra-usage-used",
]

STATE = {
    "account": {
        "rate_limits": {
            "secondary": {"used_percent": 42.0, "resets_at": 1790000000},
        },
        "plan_type": "pro",
    },
    "thread": {
        "model": {"display_name": "GPT-6.2 Astra", "reasoning_level": "high"},
    },
}


def read_statusline_widgets(state):
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "resources/read",
        "params": {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: state}},
    }
    completed = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        timeout=10,
    )
    reply = json.loads(completed.stdout.splitlines()[0])
    content = reply["result"]["contents"][0]
    tree = json.loads(content["text"])
    widgets = {}
    ordered_labels = []
    for child in tree["children"]:
        label, value = child["text"].split(": ", 1)
        widgets[label] = value
        ordered_labels.append(label)
    return ordered_labels, widgets


def test_should_return_every_ccstatusline_widget_with_weekly_usage_first():
    labels, widgets = read_statusline_widgets(STATE)

    assert labels == WIDGET_LABELS
    assert widgets["weekly"] == "42%"


def test_should_show_tier_as_n_a_even_when_the_account_reports_a_plan():
    _, widgets = read_statusline_widgets(STATE)

    assert widgets["tier"] == "n/a"
