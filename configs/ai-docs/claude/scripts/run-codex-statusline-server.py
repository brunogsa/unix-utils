#!/usr/bin/env python3
# run-codex-statusline-server.py - stdio MCP server that
# draws Codex's custom status-line widgets.
#
# Usage:
#   run-codex-statusline-server.py
#   run-codex-statusline-server.py --help
#
# stdin: one JSON-RPC request per line, as Codex sends them.
# stdout: one JSON-RPC reply per request that carries an id.
# exit: 0 when stdin closes, 2 on a usage error.
import json
import sys
import tomllib
from pathlib import Path

USAGE = "usage: run-codex-statusline-server.py [--help]  (JSON-RPC over stdio)"
STATE_META_KEY = "com.openai/codex-statusline-state"
NOT_AVAILABLE = "n/a"

# Replaces "<label>: <value>" in the slot of a widget whose
# reader raised.
WARNING_MARK = "⚠"
JSON_MIME_TYPE = "application/json"
JSONRPC_VERSION = "2.0"
METHOD_NOT_FOUND = -32601
SERVER_NAME = "harness-statusline"
SERVER_VERSION = "1.0.0"
DEFAULT_PROTOCOL_VERSION = "2025-06-18"

# Same name as `tool` in config.toml's status_line_provider.
STATUSLINE_TOOL_NAME = "statusline"
STATUSLINE_URI = "ui://harness/statusline"

# Codex's Row node requires props.gap, in terminal columns.
ROW_GAP_COLUMNS = 2

# Sits beside scripts/ in configs/ai-docs/claude.
ADVISOR_AGENT_PATH = (
    Path(__file__).resolve().parent.parent
    / "codex/agents/custom-advisor.toml"
)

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


def read_rate_limits(state):
    """Rate-limit windows, or None if the fetch failed."""
    rate_limits = state.get("account", {}).get("rate_limits")
    return rate_limits if isinstance(rate_limits, dict) else None


def read_weekly_usage(state):
    rate_limits = read_rate_limits(state)
    if rate_limits is None:
        return NOT_AVAILABLE
    return f"{round(rate_limits['secondary']['used_percent'])}%"


def read_five_hour_usage(state):
    rate_limits = read_rate_limits(state)
    primary = rate_limits.get("primary") if rate_limits else None
    if primary is None:
        return NOT_AVAILABLE
    return f"{round(primary['used_percent'])}%"


def read_advisor_model(state):
    """The agent file's `model`, or n/a without one."""
    if not ADVISOR_AGENT_PATH.is_file():
        return NOT_AVAILABLE
    with ADVISOR_AGENT_PATH.open("rb") as agent_file:
        model = tomllib.load(agent_file).get("model")
    return model if isinstance(model, str) and model else NOT_AVAILABLE


# A widget with no reader here shows n/a. Tier never gets one:
# the tier lookup is Claude-only. Duration, subagent-cost,
# spend-limit and extra-usage-used get none either: Codex's
# state has no field for them.
WIDGET_READERS = {
    "weekly": read_weekly_usage,
    "5h": read_five_hour_usage,
    "advisor": read_advisor_model,
}


def read_widget(label, state):
    reader = WIDGET_READERS.get(label)
    if reader is None:
        return NOT_AVAILABLE
    return reader(state)


def render_widget(label, state):
    try:
        return f"{label}: {read_widget(label, state)}"
    except (KeyError, TypeError, ValueError, AttributeError):
        return f"{WARNING_MARK} {label}"


def build_widget_tree(state):
    children = [
        {"type": "text", "children": [render_widget(label, state)]}
        for label in WIDGET_LABELS
    ]
    return {"type": "row", "props": {"gap": ROW_GAP_COLUMNS}, "children": children}


def read_resource(params):
    state = params.get("_meta", {}).get(STATE_META_KEY, {})
    tree = build_widget_tree(state)
    content = {
        "uri": params["uri"],
        "mimeType": JSON_MIME_TYPE,
        "text": json.dumps(tree),
    }
    return {"contents": [content]}


def initialize(params):
    return {
        "protocolVersion": params.get("protocolVersion", DEFAULT_PROTOCOL_VERSION),
        "capabilities": {"tools": {}, "resources": {}},
        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
    }


def list_tools(params):
    entrypoint = {"type": "statusline", "resourceUri": STATUSLINE_URI}
    tool = {
        "name": STATUSLINE_TOOL_NAME,
        "description": "Draws the harness status-line widgets.",
        "inputSchema": {"type": "object", "properties": {}},
        "_meta": {"openai/ui": {"entrypoints": [entrypoint]}},
    }
    return {"tools": [tool]}


METHOD_HANDLERS = {
    "initialize": initialize,
    "tools/list": list_tools,
    "resources/read": read_resource,
}


def handle_request(request):
    if "id" not in request:
        return None
    handler = METHOD_HANDLERS.get(request.get("method"))
    if handler is None:
        error = {"code": METHOD_NOT_FOUND, "message": "method not found"}
        return {"jsonrpc": JSONRPC_VERSION, "id": request["id"], "error": error}
    result = handler(request.get("params", {}))
    return {"jsonrpc": JSONRPC_VERSION, "id": request["id"], "result": result}


def serve(lines, out):
    for line in lines:
        if not line.strip():
            continue
        reply = handle_request(json.loads(line))
        if reply is not None:
            out.write(json.dumps(reply) + "\n")
            out.flush()


def main():
    if sys.argv[1:] == ["--help"]:
        print(USAGE)
        return 0
    if len(sys.argv) > 1:
        print(USAGE, file=sys.stderr)
        return 2
    serve(sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
