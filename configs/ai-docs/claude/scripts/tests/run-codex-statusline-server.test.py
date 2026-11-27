"""Blackbox tests for run-codex-statusline-server.py.

The script is a stdio MCP server that Codex's status-line
provider calls. These tests speak JSON-RPC to it over a pipe,
as Codex does, and read the widget row it returns.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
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


def send_request(method, params, home=None):
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    env = {**os.environ, "HOME": home} if home else None
    completed = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        timeout=10,
        env=env,
    )
    return json.loads(completed.stdout.splitlines()[0])


def read_statusline_tree(state):
    reply = send_request(
        "resources/read",
        {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: state}},
    )
    content = reply["result"]["contents"][0]
    return json.loads(content["text"])


# Mirrors Codex's UiNode decoder at tag rust-v0.171.0, in
# codex-rs/tui/src/ui_tree.rs: node kinds with serde
# deny_unknown_fields at :30-60, text props at :62-76, link and
# row props at :85-91 and :108-128, row wrap at :131-137.
#
# The size caps are in ui_tree/decode.rs:17-48.
#
# A leaf string is a bare JSON string (ui_tree.rs:58-59,
# untagged). Text keeps its string leaves in `children`, and has
# no `text` field.
MAX_GAP = (1 << 53) - 1
MAX_TREE_BYTES = 64 * 1024
MAX_NODES = 256
MAX_DEPTH = 16
MAX_TEXT_BYTES = 16 * 1024
NODE_PROPS = {
    "text": ({"color", "weight", "italic", "underline"}, False),
    "link": ({"href", "title"}, True),
    "row": ({"gap", "background", "wrap"}, True),
    "bold": (set(), None),
    "italic": (set(), None),
    "underline": (set(), None),
}


def validate_ui_tree(tree, serialized):
    assert len(serialized.encode()) <= MAX_TREE_BYTES
    counts = {"nodes": 0, "text_bytes": 0}
    if tree is not None:
        validate_ui_node(tree, 0, counts)
    assert counts["nodes"] <= MAX_NODES
    assert counts["text_bytes"] <= MAX_TEXT_BYTES


def validate_ui_node(node, depth, counts):
    assert depth <= MAX_DEPTH
    counts["nodes"] += 1
    if isinstance(node, str):
        counts["text_bytes"] += len(node.encode())
        return
    assert isinstance(node, dict), node
    kind = node.get("type")
    assert kind in NODE_PROPS, f"unknown node type {kind!r}"
    allowed_props, props_required = NODE_PROPS[kind]
    assert set(node) <= {"type", "props", "children"}, set(node)
    assert isinstance(node.get("children"), list), "children is required"
    props = node.get("props")
    if props_required is None:
        assert props is None, f"{kind} takes no props"
    else:
        assert not props_required or props is not None, f"{kind} needs props"
        assert set(props or {}) <= allowed_props, set(props) - allowed_props
    if kind == "row":
        gap = props["gap"]
        assert isinstance(gap, int) and not isinstance(gap, bool)
        assert 0 <= gap <= MAX_GAP
    for child in node["children"]:
        if child is not None:
            validate_ui_node(child, depth + 1, counts)


def read_statusline_widgets(state):
    tree = read_statusline_tree(state)
    widgets = {}
    ordered_labels = []
    for child in tree["children"]:
        label, value = child["children"][0].split(": ", 1)
        widgets[label] = value
        ordered_labels.append(label)
    return ordered_labels, widgets


def read_statusline_leaves(state):
    tree = read_statusline_tree(state)
    return [child["children"][0] for child in tree["children"]]


STATE_WITH_BROKEN_5H_WINDOW = {
    "account": {
        "rate_limits": {
            "primary": {"resets_at": 1789990000},
            "secondary": {"used_percent": 42.0, "resets_at": 1790000000},
        },
    },
}


def test_should_keep_every_other_item_when_one_widget_fails():
    leaves = read_statusline_leaves(STATE_WITH_BROKEN_5H_WINDOW)

    assert len(leaves) == len(WIDGET_LABELS)
    assert "weekly: 42%" in leaves
    assert "tier: n/a" in leaves
    assert "model: n/a" in leaves


def test_should_mark_the_failed_widget_with_a_warning():
    leaves = read_statusline_leaves(STATE_WITH_BROKEN_5H_WINDOW)

    assert leaves[WIDGET_LABELS.index("5h")] == "⚠ 5h"
    assert [leaf for leaf in leaves if "⚠" in leaf] == ["⚠ 5h"]


def test_should_show_weekly_and_5h_as_n_a_when_the_usage_fetch_fails():
    for account in [{}, {"rate_limits": None}, {"rate_limits": "unavailable"}]:
        leaves = read_statusline_leaves({"account": account})

        assert leaves[WIDGET_LABELS.index("weekly")] == "weekly: n/a", account
        assert leaves[WIDGET_LABELS.index("5h")] == "5h: n/a", account


def test_should_emit_only_node_shapes_codex_ui_node_decoder_accepts():
    serialized = send_request(
        "resources/read",
        {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: STATE}},
    )["result"]["contents"][0]["text"]

    validate_ui_tree(json.loads(serialized), serialized)


def test_should_answer_resources_read_with_exactly_one_text_content_typed_application_json():
    reply = send_request(
        "resources/read",
        {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: STATE}},
    )

    contents = reply["result"]["contents"]
    assert len(contents) == 1
    assert contents[0]["mimeType"] == "application/json"
    assert contents[0]["uri"] == STATUSLINE_URI
    assert isinstance(contents[0]["text"], str)
    assert "blob" not in contents[0]


ADVISOR_TOML_RELATIVE_PATH = Path("codex/agents/custom-advisor.toml")


def read_leaves_from_script_copy(advisor_toml_text):
    """Run a script copy in a temp tree shaped like the repo.

    The script finds the advisor file relative to itself, so
    the copy sees only the toml this test writes (none when
    advisor_toml_text is None).
    """
    with tempfile.TemporaryDirectory() as root:
        scripts_dir = Path(root) / "scripts"
        scripts_dir.mkdir()
        script_copy = scripts_dir / SCRIPT.name
        script_copy.write_text(SCRIPT.read_text())
        if advisor_toml_text is not None:
            toml_path = Path(root) / ADVISOR_TOML_RELATIVE_PATH
            toml_path.parent.mkdir(parents=True)
            toml_path.write_text(advisor_toml_text)
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "resources/read",
            "params": {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: STATE}},
        }
        completed = subprocess.run(
            [sys.executable, str(script_copy)],
            input=json.dumps(request) + "\n",
            capture_output=True,
            text=True,
            timeout=10,
        )
    reply = json.loads(completed.stdout.splitlines()[0])
    tree = json.loads(reply["result"]["contents"][0]["text"])
    return [child["children"][0] for child in tree["children"]]


def test_should_show_advisor_as_n_a_when_the_custom_advisor_agent_file_is_absent():
    leaves = read_leaves_from_script_copy(None)

    assert [leaf for leaf in leaves if leaf.startswith("advisor: ")] == ["advisor: n/a"]


def test_should_show_the_model_named_in_the_custom_advisor_agent_file():
    leaves = read_leaves_from_script_copy(
        'name = "custom-advisor"\nmodel = "gpt-6.2-astra"\n'
    )

    assert "advisor: gpt-6.2-astra" in leaves


def test_should_warn_only_on_advisor_while_other_widgets_render_when_the_agent_file_is_not_valid_toml():
    leaves = read_leaves_from_script_copy('model = "gpt-6.2-astra\nname = [unclosed')

    assert leaves[WIDGET_LABELS.index("advisor")] == "⚠ advisor"
    assert [leaf for leaf in leaves if "⚠" in leaf] == ["⚠ advisor"]
    assert len(leaves) == len(WIDGET_LABELS)


def test_should_show_advisor_as_n_a_when_the_agent_file_has_no_model_key():
    leaves = read_leaves_from_script_copy('name = "custom-advisor"\n')

    assert "advisor: n/a" in leaves


def test_should_show_a_warning_in_place_of_a_widget_whose_reply_passes_the_text_cap_while_the_others_render():
    oversized_model = "g" * (MAX_TEXT_BYTES + 1)

    leaves = read_leaves_from_script_copy(f'model = "{oversized_model}"\n')

    assert leaves[WIDGET_LABELS.index("advisor")] == "⚠ advisor"
    assert leaves[WIDGET_LABELS.index("weekly")] == "weekly: 42%"
    assert leaves[WIDGET_LABELS.index("tier")] == "tier: n/a"
    assert [leaf for leaf in leaves if "⚠" in leaf] == ["⚠ advisor"]


def load_server_module():
    spec = importlib.util.spec_from_file_location("statusline_server", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def nested_bold(levels):
    node = "deep"
    for _ in range(levels):
        node = {"type": "bold", "children": [node]}
    return node


def test_should_flag_a_widget_reply_past_256_nodes_but_not_one_at_256():
    server = load_server_module()
    row_with_255_leaves = {"type": "row", "props": {"gap": 1}, "children": ["a"] * 255}
    row_with_256_leaves = {"type": "row", "props": {"gap": 1}, "children": ["a"] * 256}

    assert not server.exceeds_ui_caps(row_with_255_leaves)
    assert server.exceeds_ui_caps(row_with_256_leaves)


def test_should_flag_a_widget_reply_past_depth_16_but_not_one_at_depth_16():
    server = load_server_module()

    assert not server.exceeds_ui_caps(nested_bold(16))
    assert server.exceeds_ui_caps(nested_bold(17))


def test_should_flag_a_widget_reply_past_64_kib_of_json_while_its_text_stays_under_16_kib():
    server = load_server_module()
    many_short_leaves = {"type": "bold", "children": ["x" * 8] * 255}
    padded_props = {"type": "link", "props": {"href": "h" * MAX_TREE_BYTES}, "children": []}

    assert not server.exceeds_ui_caps(many_short_leaves)
    assert server.exceeds_ui_caps(padded_props)


def test_should_show_a_warning_for_a_slow_widget_within_the_deadline_while_the_others_render():
    server = load_server_module()
    release_slow_widget = threading.Event()

    def stuck_reader(state):
        release_slow_widget.wait(timeout=5)
        return "late"

    server.WIDGET_READERS["weekly"] = stuck_reader
    started = time.monotonic()
    try:
        tree = server.build_widget_tree(STATE, deadline_seconds=0.3)
        elapsed = time.monotonic() - started
    finally:
        release_slow_widget.set()

    leaves = [child["children"][0] for child in tree["children"]]
    assert leaves[WIDGET_LABELS.index("weekly")] == "⚠ weekly"
    assert leaves[WIDGET_LABELS.index("5h")] == "5h: n/a"
    assert leaves[WIDGET_LABELS.index("tier")] == "tier: n/a"
    assert elapsed < 2


def test_should_run_widget_readers_in_parallel_so_two_slow_ones_cost_one_deadline():
    server = load_server_module()
    release = threading.Event()

    def stuck_reader(state):
        release.wait(timeout=5)
        return "late"

    server.WIDGET_READERS["weekly"] = stuck_reader
    server.WIDGET_READERS["5h"] = stuck_reader
    started = time.monotonic()
    try:
        tree = server.build_widget_tree(STATE, deadline_seconds=0.5)
        elapsed = time.monotonic() - started
    finally:
        release.set()

    leaves = [child["children"][0] for child in tree["children"]]
    assert leaves[WIDGET_LABELS.index("weekly")] == "⚠ weekly"
    assert leaves[WIDGET_LABELS.index("5h")] == "⚠ 5h"
    assert elapsed < 0.9


# Codex drops a provider reply after 5 s.
CODEX_PROVIDER_TIMEOUT_SECONDS = 5

# Time the reply may spend past the widget deadline.
REPLY_OVERHEAD_SECONDS = 0.5


def test_should_write_the_whole_statusline_reply_within_the_widget_deadline_plus_overhead_when_one_widget_never_returns():
    server = load_server_module()
    release_stuck_widget = threading.Event()

    def stuck_reader(state):
        release_stuck_widget.wait(timeout=10)
        return "late"

    server.WIDGET_READERS["weekly"] = stuck_reader
    server.WIDGET_DEADLINE_SECONDS = 0.3
    request = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "resources/read",
        "params": {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: STATE}},
    }
    out = io.StringIO()
    started = time.monotonic()
    try:
        server.serve([json.dumps(request) + "\n"], out)
        elapsed = time.monotonic() - started
    finally:
        release_stuck_widget.set()

    reply = json.loads(out.getvalue().splitlines()[0])
    tree = json.loads(reply["result"]["contents"][0]["text"])
    leaves = [child["children"][0] for child in tree["children"]]
    assert leaves[WIDGET_LABELS.index("weekly")] == "⚠ weekly"
    assert elapsed < 0.3 + REPLY_OVERHEAD_SECONDS


def test_should_keep_the_widget_deadline_plus_reply_overhead_under_codex_five_second_provider_timeout():
    server = load_server_module()

    assert (
        server.WIDGET_DEADLINE_SECONDS + REPLY_OVERHEAD_SECONDS
        < CODEX_PROVIDER_TIMEOUT_SECONDS
    )


def test_should_return_every_ccstatusline_widget_with_weekly_usage_first():
    labels, widgets = read_statusline_widgets(STATE)

    assert labels == WIDGET_LABELS
    assert widgets["weekly"] == "42%"


def test_should_show_tier_as_n_a_even_when_the_account_reports_a_plan():
    _, widgets = read_statusline_widgets(STATE)

    assert widgets["tier"] == "n/a"


def test_should_show_the_5h_slot_from_the_primary_rate_limit_window():
    state = {
        "account": {
            "rate_limits": {
                "primary": {"used_percent": 17.4, "resets_at": 1789990000},
                "secondary": {"used_percent": 42.0, "resets_at": 1790000000},
            },
        },
    }

    _, widgets = read_statusline_widgets(state)

    assert widgets["5h"] == "17%"


def test_should_show_the_5h_slot_as_n_a_when_the_snapshot_has_no_primary_window():
    _, widgets = read_statusline_widgets(STATE)

    assert widgets["5h"] == "n/a"


def test_should_show_duration_subagent_cost_spend_limit_and_extra_usage_used_as_n_a():
    state = {
        **STATE,
        "thread": {**STATE["thread"], "usage": {"cost": {"total_cost_usd": 1.37}}},
    }

    _, widgets = read_statusline_widgets(state)

    for label in ["duration", "subagent-cost", "spend-limit", "extra-usage-used"]:
        assert widgets[label] == "n/a", label


def send_lines(lines):
    completed = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input="".join(json.dumps(line) + "\n" for line in lines),
        capture_output=True,
        text=True,
        timeout=10,
    )
    return [json.loads(out) for out in completed.stdout.splitlines()]


def test_should_write_no_reply_to_a_request_that_carries_no_id():
    notification = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    probe = {"jsonrpc": "2.0", "id": 9, "method": "tools/list", "params": {}}

    replies = send_lines([notification, probe])

    assert [reply["id"] for reply in replies] == [9]


def test_should_answer_an_unknown_method_with_method_not_found():
    request = {"jsonrpc": "2.0", "id": 4, "method": "prompts/list", "params": {}}

    (reply,) = send_lines([request])

    assert reply["id"] == 4
    assert reply["error"]["code"] == -32601
    assert "result" not in reply


def test_should_list_the_statusline_entrypoint_under_meta_openai_ui_entrypoints_in_its_tools_list_reply():
    reply = send_request("tools/list", {})

    tools = reply["result"]["tools"]
    assert len(tools) == 1
    entrypoints = tools[0]["_meta"]["openai/ui"]["entrypoints"]
    assert entrypoints == [{"type": "statusline", "resourceUri": STATUSLINE_URI}]


def test_should_answer_initialize_with_a_tools_capability_and_server_info():
    reply = send_request(
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "codex-tui", "version": "0.0.0"},
        },
    )

    result = reply["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert "tools" in result["capabilities"]
    assert result["serverInfo"]["name"] == "harness-statusline"
