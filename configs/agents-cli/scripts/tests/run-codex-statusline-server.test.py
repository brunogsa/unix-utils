"""Blackbox tests for run-codex-statusline-server.py.

The script is a stdio MCP server that Codex's status-line
provider calls. These tests speak JSON-RPC to it over a pipe,
as Codex does, and read the footer tree it returns. The
fixture state has the shape of Codex's StatuslineState
(codex-rs/tui/src/chatwidget/statusline_state.rs at tag
rust-v0.172.0), whose rate limits are a list of snapshots.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from select import select
from types import SimpleNamespace
from uuid import uuid4

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "run-codex-statusline-server.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT
STATE_META_KEY = "com.openai/codex-statusline-state"
STATUSLINE_URI = "ui://harness/statusline"

NOW = 1_790_000_000
FIVE_HOUR_RESET = NOW + 2 * 3600 + 10 * 60
WEEKLY_RESET = NOW + 5 * 86400 + 9 * 3600 + 47 * 60
THREAD_ID = "019b3c52-7e1a-7d44-8f0b-2c6a91d4e5f3"
THREE_HOURS_AND_A_MINUTE = 3 * 3600 + 60


def build_state(**overrides):
    state = {
        "account": {
            "rate_limits": [
                {
                    "limit_id": "codex",
                    "limit_name": None,
                    "primary_limit": {
                        "used_percent": 17.4,
                        "window_minutes": 300,
                        "resets_at": FIVE_HOUR_RESET,
                    },
                    "secondary_limit": {
                        "used_percent": 9.0,
                        "window_minutes": 10080,
                        "resets_at": WEEKLY_RESET,
                    },
                }
            ],
        },
        "thread": {
            "id": THREAD_ID,
            "model": {
                "id": "gpt-6.2-astra",
                "display_name": "GPT-6.2 Astra",
                "reasoning_level": "high",
            },
            "usage": {
                "context": {
                    "context_window_size": 200000,
                    "used_tokens": 155500,
                    "used_percentage": 78,
                },
                "cost": {"total_cost_usd": 1.37},
            },
        },
    }
    state.update(overrides)
    return state


STATE = build_state()
ADVISOR_POLICY = CLI_SCRIPT.with_name("advisor_policy.py")
ADVISOR_STATUS = subprocess.check_output([sys.executable, str(ADVISOR_POLICY)], text=True).strip()
LINE_ONE = f"GPT-6.2 Astra high {ADVISOR_STATUS} · Ctx 155.5k 78% · $1.37 · ⏱ 3h"
LINE_TWO = "5h 17% ▓▓░░░│░░░░ in 2hr 10m · 7d 9% ▓░│░░░░░░░ in 5d 9hr 47m"


def send_request(method, params, script=CLI_SCRIPT):
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    completed = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        timeout=10,
    )
    return json.loads(completed.stdout.splitlines()[0])


def read_statusline_tree(state, script=CLI_SCRIPT):
    reply = send_request(
        "resources/read",
        {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: state}},
        script=script,
    )
    content = reply["result"]["contents"][0]
    return json.loads(content["text"])


def flatten_text(node):
    """A node's string leaves in order, as the footer shows."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    return "".join(flatten_text(child) for child in node["children"])


def colored_leaves(node):
    """(text, color) for every text node that sets a color."""
    if not isinstance(node, dict):
        return []
    found = []
    color = (node.get("props") or {}).get("color")
    if color is not None:
        found.append((flatten_text(node), color))
    for child in node["children"]:
        found.extend(colored_leaves(child))
    return found


# Mirrors Codex's UiNode decoder at tag rust-v0.172.0, in
# codex-rs/tui/src/ui_tree.rs: node kinds with serde
# deny_unknown_fields, text props (color, weight, italic,
# underline), link and row props, row wrap.
#
# The size caps are in ui_tree/decode.rs.
#
# A leaf string is a bare JSON string (untagged). Text keeps
# its string leaves in `children`, and has no `text` field.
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
        assert set(props or {}) <= allowed_props, set(props or {}) - allowed_props
    if kind == "row":
        assert props is not None
        gap = props["gap"]
        assert isinstance(gap, int) and not isinstance(gap, bool)
        assert 0 <= gap <= MAX_GAP
    for child in node["children"]:
        if child is not None:
            validate_ui_node(child, depth + 1, counts)


def load_server_module():
    spec = importlib.util.spec_from_file_location("run-codex-statusline-server", SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def scratchpad_imported_by(script):
    run = subprocess.run(
        [sys.executable, "-I", "-c", (
            "import runpy, sys; from pathlib import Path; "
            "script = Path(sys.argv[1]); sys.path.insert(0, str(script.parent)); "
            "runpy.run_path(str(script), run_name='run-codex-statusline-server'); "
            "print(sys.modules['codex_scratchpad'].__file__)"
        ), str(script)],
        capture_output=True, text=True, check=False, timeout=10,
    )
    assert run.returncode == 0, run.stderr
    return Path(run.stdout.strip()).resolve()


def test_should_prefer_scratchpad_next_to_the_mirrored_statusline_script(tmp_path):
    source = CLI_SCRIPT.resolve().parent
    checkout = tmp_path / "scripts"
    sandbox = checkout / "mutants"
    sandbox.mkdir(parents=True)
    (tmp_path / "hooks").symlink_to(source.parent / "hooks", target_is_directory=True)
    server = checkout / CLI_SCRIPT.name
    shutil.copyfile(CLI_SCRIPT, server)
    for name in ("codex_subagents.py", "codex_pricing.py", "codex_tasklist.py", "statusline_tier"):
        original = source / name
        for directory in (checkout, sandbox):
            (directory / name).symlink_to(original, target_is_directory=original.is_dir())

    for directory in (checkout, sandbox):
        shutil.copyfile(source / "codex_scratchpad.py", directory / "codex_scratchpad.py")
    mirrored = sandbox / server.name
    mirrored.symlink_to(server)

    assert scratchpad_imported_by(mirrored) == (sandbox / "codex_scratchpad.py").resolve()


def test_should_load_checkout_siblings_for_an_installed_statusline_symlink(tmp_path):
    installed = tmp_path / CLI_SCRIPT.name
    installed.symlink_to(CLI_SCRIPT)

    assert scratchpad_imported_by(installed) == CLI_SCRIPT.with_name("codex_scratchpad.py").resolve()


def write_rollout(sessions_root, thread_id, start_iso, *, day_dir=None):
    """A rollout file named the way Codex names it.

    Path: sessions/YYYY/MM/DD/rollout-<ts>-<thread id>.jsonl,
    opening with a timestamped line."""
    day_dir = day_dir or sessions_root / "2026" / "11" / "27"
    day_dir.mkdir(parents=True, exist_ok=True)
    first_line = {"timestamp": start_iso, "type": "session_meta", "payload": {"id": thread_id}}
    rollout = day_dir / f"rollout-2026-11-27T10-00-00-{thread_id}.jsonl"
    rollout.write_text(json.dumps(first_line) + "\n" + json.dumps({"timestamp": start_iso}) + "\n")
    return rollout


def iso_utc(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(epoch))


def load_server_with_fixed_clock(
    tmp_path,
    session_start: int | str | None = NOW - THREE_HOURS_AND_A_MINUTE,
):
    """The server with its clock at NOW.

    Its sessions root is a temp dir holding the session's
    rollout, or no rollout when session_start is None."""
    server = load_server_module()
    setattr(server, "current_time", lambda: NOW)
    sessions_root = tmp_path / "sessions"
    sessions_root.mkdir()
    if session_start is not None:
        is_raw_stamp = isinstance(session_start, str)
        start_iso = session_start if is_raw_stamp else iso_utc(session_start)
        write_rollout(sessions_root, THREAD_ID, start_iso)
    setattr(server, "CODEX_SESSIONS_ROOT", sessions_root)
    setattr(server, "CODEX_SYSTEM_CONFIG_PATH", tmp_path / "config.toml")
    return server


def render(tmp_path, state, **clock_options):
    server = load_server_with_fixed_clock(tmp_path, **clock_options)
    return server.build_widget_tree(state)


def render_text(tmp_path, state, **clock_options):
    return flatten_text(render(tmp_path, state, **clock_options))


def test_should_render_the_two_claude_hud_lines_from_a_real_codex_state(tmp_path):
    text = render_text(tmp_path, STATE)

    assert text == f"{LINE_ONE}\n{LINE_TWO}"


def test_should_prefix_the_first_hud_line_with_the_latest_subscription_plan(tmp_path):
    server = load_server_with_fixed_clock(tmp_path)
    rollout = server.codex_subagents.find_thread_rollout(server.CODEX_SESSIONS_ROOT, THREAD_ID)
    with rollout.open("a") as stream:
        for plan_type in ("plus", "prolite"):
            record = {
                "timestamp": iso_utc(NOW),
                "type": "event_msg",
                "payload": {
                    "type": "token_count",
                    "info": None,
                    "rate_limits": {"limit_id": "codex", "plan_type": plan_type},
                },
            }
            stream.write(json.dumps(record) + "\n")

    text = flatten_text(server.build_widget_tree(STATE))

    assert text == f"[Pro 100] {LINE_ONE}\n{LINE_TWO}"


def test_should_find_the_latest_complete_plan_near_the_end_and_follow_appends_and_rewrites(
    tmp_path, monkeypatch,
):
    server = load_server_with_fixed_clock(tmp_path)
    rollout = server.codex_subagents.find_thread_rollout(server.CODEX_SESSIONS_ROOT, THREAD_ID)

    def plan(name):
        return json.dumps({
            "type": "event_msg",
            "payload": {"type": "token_count", "rate_limits": {"plan_type": name}},
        })

    with rollout.open("a") as stream:
        stream.write(plan("free") + "\n")
        stream.write(json.dumps({"text": "x" * (8 * 1024**2)}) + "\n")
        stream.write(plan("plus") + "\n")
        stream.write('{"plan_type":' + "x" * (128 * 1024) + "\n")
        stream.write(plan("prolite"))

    bytes_read = []
    original_open = Path.open

    class MeasuredFile(io.FileIO):
        def readinto(self, buffer):
            size = super().readinto(buffer)
            bytes_read.append(size)
            return size

    def measure_reads(path, mode="r", *args, **kwargs):
        if path == rollout and mode == "rb":
            return io.BufferedReader(MeasuredFile(path, mode))
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", measure_reads)
    assert server.read_subscription_plan(STATE) == [("[Plus]", None)]
    cold_bytes = sum(bytes_read)
    with rollout.open("a") as stream:
        stream.write("\n")
    assert server.read_subscription_plan(STATE) == [("[Pro 100]", None)]
    original = rollout.stat()
    with rollout.open("r+b") as stream:
        stream.seek(-len(plan("prolite")) - 1, os.SEEK_END)
        stream.write((plan("free").ljust(len(plan("prolite"))) + "\n").encode())
    os.utime(rollout, (NOW, NOW))
    assert rollout.stat().st_ino == original.st_ino
    assert rollout.stat().st_size == original.st_size
    assert server.read_subscription_plan(STATE) == [("[Free]", None)]
    assert 0 < cold_bytes <= 1024**2


def test_should_show_the_percentage_of_the_shared_compaction_limit(tmp_path):
    (tmp_path / "config.toml").write_text("model_auto_compact_token_limit = 200000\n")
    state = build_state(thread={"usage": {"context": {
        "context_window_size": 475000,
        "used_tokens": 114400,
        "used_percentage": 22,
    }}})

    text = render_text(tmp_path, state)

    assert "Ctx 114.4k 57%" in text


@pytest.mark.parametrize("config", ["invalid toml", "model_auto_compact_token_limit = 0"])
def test_should_show_context_usage_when_the_shared_compaction_limit_is_unusable(
    tmp_path, config
):
    (tmp_path / "config.toml").write_text(config)

    assert render_text(tmp_path, STATE) == f"{LINE_ONE}\n{LINE_TWO}"


def test_should_color_the_model_cyan_and_the_session_cost_green(tmp_path):
    leaves = colored_leaves(render(tmp_path, STATE))

    assert ("GPT-6.2 Astra", "cyan") in leaves
    assert ("$1.37", "green") in leaves


def test_should_print_values_with_no_label_prefix(tmp_path):
    text = render_text(tmp_path, STATE)

    for label in ["weekly:", "5h:", "model:", "effort:", "advisor:", "context-length"]:
        assert label not in text


def test_should_drop_the_context_and_cost_segments_instead_of_printing_n_a_when_codex_sends_neither(
    tmp_path,
):
    state = build_state(
        thread={"model": {"display_name": "GPT-6.2 Astra", "reasoning_level": "high"}}
    )

    first_line = render_text(tmp_path, state).split("\n")[0]

    assert first_line == f"GPT-6.2 Astra high {ADVISOR_STATUS} · ⏱ n/a"


@pytest.mark.parametrize(
    ("policy_enabled", "status"),
    [(True, "on"), (False, "off"), (None, "off")],
    ids=["enabled", "disabled", "missing"],
)
def test_should_render_the_advisor_status_without_an_agent_file(tmp_path, policy_enabled, status):
    script = tmp_path / CLI_SCRIPT.name
    shutil.copy(CLI_SCRIPT, script)
    for name in ("codex_subagents.py", "codex_pricing.py", "codex_scratchpad.py", "codex_tasklist.py"):
        (tmp_path / name).symlink_to(CLI_SCRIPT.with_name(name))
    (tmp_path / "statusline_tier").symlink_to(CLI_SCRIPT.with_name("statusline_tier"), target_is_directory=True)
    if policy_enabled is not None:
        source = ADVISOR_POLICY.read_text(encoding="utf-8")
        policy_assignment = f"ADVISOR_ENABLED = {policy_enabled}"
        source = "\n".join(
            policy_assignment if line.startswith("ADVISOR_ENABLED = ") else line
            for line in source.splitlines()
        )
        (tmp_path / ADVISOR_POLICY.name).write_text(source + "\n", encoding="utf-8")

    text = flatten_text(read_statusline_tree(STATE, script))

    assert text.splitlines()[0].startswith(f"GPT-6.2 Astra high {status} · Ctx")


@pytest.mark.parametrize(
    "account",
    [{}, {"rate_limits": None}, {"rate_limits": "unavailable"}, {"rate_limits": []}],
    ids=["no key", "null", "not a list", "no snapshot"],
)
def test_should_hide_the_usage_line_when_no_limits_are_available(
    tmp_path, account
):
    state = build_state(account=account)

    text = render_text(tmp_path, state)

    assert text == LINE_ONE


def test_should_drop_the_weekly_segment_when_the_snapshot_has_no_secondary_window(
    tmp_path,
):
    limit = build_state()["account"]["rate_limits"][0]
    limit["secondary_limit"] = None
    state = build_state(account={"rate_limits": [limit]})

    second_line = render_text(tmp_path, state).split("\n")[1]

    assert second_line == "5h 17% ▓▓░░░│░░░░ in 2hr 10m"


def test_should_warn_in_place_of_a_widget_whose_window_is_malformed_while_the_rest_render(
    tmp_path,
):
    limit = build_state()["account"]["rate_limits"][0]
    limit["primary_limit"] = {"resets_at": FIVE_HOUR_RESET}
    state = build_state(account={"rate_limits": [limit]})

    text = render_text(tmp_path, state)

    assert text == f"{LINE_ONE}\n⚠ short limit · 7d 9% ▓░│░░░░░░░ in 5d 9hr 47m"


def render_second_line(tmp_path, primary_limit, secondary_limit):
    limit = build_state()["account"]["rate_limits"][0]
    limit["primary_limit"] = primary_limit
    limit["secondary_limit"] = secondary_limit
    state = build_state(account={"rate_limits": [limit]})
    return render_text(tmp_path, state).split("\n")[1]


def test_should_label_a_lone_seven_day_primary_window_7d_never_5h(tmp_path):
    seven_day_window = {
        "used_percent": 17.4,
        "window_minutes": 10080,
        "resets_at": FIVE_HOUR_RESET,
    }

    second_line = render_second_line(tmp_path, seven_day_window, None)

    assert second_line == "7d 17% ▓▓░░░░░░░│ in 2hr 10m"


def test_should_label_a_one_day_window_1d(tmp_path):
    one_day_window = {
        "used_percent": 40.0,
        "window_minutes": 1440,
        "resets_at": NOW + 3 * 3600,
    }

    second_line = render_second_line(tmp_path, one_day_window, None)

    assert second_line.startswith("1d 40% ")


def test_should_show_the_shorter_window_first_when_primary_is_the_longer_one(tmp_path):
    seven_day_window = {
        "used_percent": 9.0,
        "window_minutes": 10080,
        "resets_at": WEEKLY_RESET,
    }
    five_hour_window = {
        "used_percent": 17.4,
        "window_minutes": 300,
        "resets_at": FIVE_HOUR_RESET,
    }

    second_line = render_second_line(tmp_path, seven_day_window, five_hour_window)

    assert second_line == LINE_TWO


def test_should_warn_instead_of_guessing_a_label_when_a_window_has_no_length(tmp_path):
    lengthless_window = {"used_percent": 17.4, "resets_at": FIVE_HOUR_RESET}

    second_line = render_second_line(tmp_path, lengthless_window, None)

    assert second_line == "⚠ short limit"


def test_should_never_fill_the_5h_slot_with_a_lone_seven_day_window_that_has_no_used_percent(
    tmp_path,
):
    seven_day_window = {"window_minutes": 10080, "resets_at": FIVE_HOUR_RESET}

    second_line = render_second_line(tmp_path, seven_day_window, None)

    assert second_line == "⚠ long limit"


def test_should_warn_in_place_of_a_widget_whose_reply_passes_the_text_cap_while_the_others_render(
    tmp_path,
):
    state = build_state(thread={
        **STATE["thread"],
        "model": {**STATE["thread"]["model"], "reasoning_level": "g" * (MAX_TEXT_BYTES + 1)},
    })

    text = render_text(tmp_path, state)

    assert text == (
        f"GPT-6.2 Astra ⚠ effort {ADVISOR_STATUS} · Ctx 155.5k 78% · $1.37 · ⏱ 3h\n{LINE_TWO}"
    )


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
    assert contents[0]["uri"] == STATUSLINE_URI
    assert contents[0]["mimeType"] == "application/json"
    assert isinstance(contents[0]["text"], str)


@pytest.mark.parametrize(
    ("reply", "exceeds"),
    [
        ({"type": "text", "children": ["x" * 8]}, False),
        (
            {"type": "text", "props": {"color": "h" * MAX_TREE_BYTES}, "children": ["x"]},
            True,
        ),
    ],
    ids=["under 64 KiB of json", "past 64 KiB of json"],
)
def test_should_flag_a_widget_reply_past_64_kib_of_json_while_its_text_stays_under_16_kib(
    reply, exceeds
):
    server = load_server_module()

    assert bool(server.exceeds_ui_caps(reply)) is exceeds


def control_widget_completion(server, stalled_labels):
    clock = SimpleNamespace(now=100.0)
    started = set()
    waits = {}

    class WidgetThread:
        def __init__(self, target, args, daemon):
            assert daemon is True
            self.target = target
            self.args = args
            self.label = args[0]

        def start(self):
            started.add(self.label)
            if self.label not in stalled_labels:
                self.target(*self.args)

        def join(self, timeout):
            assert started == set(server.WIDGET_LABELS)
            if self.label in stalled_labels:
                waits[self.label] = timeout
                clock.now += timeout

    server.threading = SimpleNamespace(Thread=WidgetThread, Lock=threading.Lock)
    server.time = SimpleNamespace(monotonic=lambda: clock.now)
    return clock, waits


def test_should_show_a_warning_for_a_slow_widget_within_the_deadline_while_the_others_render(tmp_path):
    server = load_server_with_fixed_clock(tmp_path)
    clock, waits = control_widget_completion(server, {"long limit"})
    started = clock.now

    tree = server.build_widget_tree(STATE, deadline_seconds=0.3)

    assert flatten_text(tree) == (
        f"{LINE_ONE}\n5h 17% ▓▓░░░│░░░░ in 2hr 10m · ⚠ long limit"
    )
    assert waits == {"long limit": pytest.approx(0.3)}
    assert clock.now - started == pytest.approx(0.3)


def test_should_run_widget_readers_in_parallel_so_two_slow_ones_cost_one_deadline(
    tmp_path,
):
    server = load_server_with_fixed_clock(tmp_path)
    clock, waits = control_widget_completion(server, {"long limit", "short limit"})
    started = clock.now

    tree = server.build_widget_tree(STATE, deadline_seconds=0.5)

    assert flatten_text(tree).split("\n")[1] == "⚠ short limit · ⚠ long limit"
    assert waits == {"short limit": pytest.approx(0.5), "long limit": 0.0}
    assert clock.now - started == pytest.approx(0.5)


def test_starts_both_live_widget_readers_before_waiting_for_either(tmp_path):
    server = load_server_with_fixed_clock(tmp_path)
    both_started = threading.Barrier(2)

    def synchronized_reader(state):
        both_started.wait(timeout=server.WIDGET_DEADLINE_SECONDS)
        return [("ready", None)]

    server.WIDGET_READERS["short limit"] = synchronized_reader
    server.WIDGET_READERS["long limit"] = synchronized_reader

    tree = server.build_widget_tree(STATE)

    assert flatten_text(tree).split("\n")[1] == "ready · ready"


# Codex drops a statusline read reply after 1 s
# (tui/src/chatwidget/statusline_reader.rs, rust-v0.172.0).
CODEX_READ_DEADLINE_SECONDS = 1

# Time the reply may spend past the widget deadline.
REPLY_OVERHEAD_SECONDS = 0.5


def test_should_write_the_whole_statusline_reply_within_the_widget_deadline_plus_overhead_when_one_widget_never_returns(
    tmp_path,
):
    server = load_server_with_fixed_clock(tmp_path)
    clock, waits = control_widget_completion(server, {"long limit"})
    setattr(server, "WIDGET_DEADLINE_SECONDS", 0.3)
    request = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "resources/read",
        "params": {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: STATE}},
    }
    out = io.StringIO()
    started = clock.now
    server.serve([json.dumps(request) + "\n"], out)

    reply = json.loads(out.getvalue().splitlines()[0])
    tree = json.loads(reply["result"]["contents"][0]["text"])
    assert "⚠ long limit" in flatten_text(tree)
    assert waits == {"long limit": pytest.approx(0.3)}
    assert clock.now - started < 0.3 + REPLY_OVERHEAD_SECONDS


def test_should_answer_inside_codex_one_second_read_deadline_with_a_warning_for_a_widget_that_never_returns(
    tmp_path,
):
    server = load_server_with_fixed_clock(tmp_path)
    release_stuck_widget = threading.Event()

    def stuck_reader(state):
        release_stuck_widget.wait(timeout=10)
        return [("late", None)]

    server.WIDGET_READERS["long limit"] = stuck_reader
    request = {
        "jsonrpc": "2.0",
        "id": 8,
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
    assert "⚠ long limit" in flatten_text(tree)
    assert elapsed < CODEX_READ_DEADLINE_SECONDS


def test_should_keep_live_widgets_visible_while_pricing_loads_once_then_show_the_recorded_cost(
    tmp_path, monkeypatch,
):
    server = load_server_with_fixed_clock(tmp_path)
    rollout = server.codex_subagents.find_thread_rollout(server.CODEX_SESSIONS_ROOT, THREAD_ID)
    with rollout.open("a") as stream:
        for record in fast_astra_usage_records():
            stream.write(json.dumps(record) + "\n")
    state = subscription_state()
    started = threading.Event()
    release = threading.Event()
    reads = []
    session_cost = server.session_rollout_cost

    def blocked_cost(thread_id):
        reads.append(thread_id)
        started.set()
        release.wait(timeout=5)
        return session_cost(thread_id)

    monkeypatch.setattr(server, "session_rollout_cost", blocked_cost)
    try:
        first_started = time.monotonic()
        first = flatten_text(server.build_widget_tree(state))
        assert time.monotonic() - first_started < CODEX_READ_DEADLINE_SECONDS
        assert started.wait(timeout=1)
        assert "loading" in first.lower()
        assert "⚠" not in first
        assert "$" not in first
        assert "GPT-6.2 Astra high" in first
        assert "7d 9%" in first
        state["thread"]["usage"]["context"]["used_tokens"] = 120_000
        second_started = time.monotonic()
        second = flatten_text(server.build_widget_tree(state))
        assert time.monotonic() - second_started < CODEX_READ_DEADLINE_SECONDS
        assert "Ctx 120.0k" in second
        assert "loading" in second.lower()
        assert reads == [THREAD_ID]
    finally:
        release.set()

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        text = flatten_text(server.build_widget_tree(state))
        if "loading" not in text.lower():
            break
    assert "~$2.31" in text
    assert "~$7.44" not in text
    assert "⚠" not in text


def test_should_allow_cold_rollout_reads_longer_than_live_widget_reads(tmp_path):
    server = load_server_with_fixed_clock(tmp_path)
    release = threading.Event()

    def slow_cost(state):
        release.wait(timeout=0.9)
        return [("~$12.34", "green")]

    def stalled_limit(state):
        release.wait(timeout=10)
        return [("late limit", None)]

    server.WIDGET_READERS["cost"] = slow_cost
    server.WIDGET_READERS["long limit"] = stalled_limit
    request = {
        "jsonrpc": "2.0",
        "id": 9,
        "method": "resources/read",
        "params": {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: STATE}},
    }
    out = io.StringIO()
    started = time.monotonic()
    try:
        server.serve([json.dumps(request) + "\n"], out)
    finally:
        release.set()

    reply = json.loads(out.getvalue())
    tree = json.loads(reply["result"]["contents"][0]["text"])
    text = flatten_text(tree)
    assert "~$12.34" in text
    assert "⚠ long limit" in text
    assert time.monotonic() - started < 5


def send_lines(lines):
    completed = subprocess.run(
        [sys.executable, str(CLI_SCRIPT)],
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


def subscription_state():
    """Codex sends token counts and credits, no total_cost_usd,
    and only a 7-day window, as on a subscription account."""
    seven_day_snapshot = {
        "limit_id": "codex",
        "limit_name": None,
        "primary_limit": {
            "used_percent": 9.0,
            "window_minutes": 10080,
            "resets_at": WEEKLY_RESET,
        },
        "secondary_limit": None,
    }
    state = build_state(account={"rate_limits": [seven_day_snapshot]})
    state["thread"]["usage"]["cost"] = {"total_credits": 12.5}
    state["thread"]["usage"]["total"] = {
        "total_input_tokens": 1_000_000,
        "cache_read_input_tokens": 600_000,
        "cache_write_input_tokens": 0,
        "other_input_tokens": 400_000,
        "output_tokens": 100_000,
    }
    return state


def first_line_of(tmp_path, state, **clock_options):
    return render_text(tmp_path, state, **clock_options).split("\n")[0]


def test_should_print_estimated_subscription_cost_and_the_weekly_window(
    tmp_path,
):
    text = render_text(tmp_path, subscription_state())

    assert text == (
        f"GPT-6.2 Astra high {ADVISOR_STATUS} · Ctx 155.5k 78% · ~$7.44 · ⏱ 3h\n"
        "7d 9% ▓░│░░░░░░░ in 5d 9hr 47m"
    )


def test_should_floor_the_session_duration_to_whole_hours_as_the_claude_hud_does(
    tmp_path,
):
    first_line = first_line_of(tmp_path, STATE, session_start=NOW - 59 * 60)

    assert first_line.endswith(" · ⏱ 0h")


def test_should_show_a_duration_of_n_a_when_no_rollout_file_holds_the_thread_id(
    tmp_path,
):
    first_line = first_line_of(tmp_path, STATE, session_start=None)

    assert first_line.endswith(" · $1.37 · ⏱ n/a")


def test_should_show_a_duration_of_n_a_when_the_rollout_first_line_has_no_timestamp(
    tmp_path,
):
    first_line = first_line_of(tmp_path, STATE, session_start="")

    assert first_line.endswith(" · ⏱ n/a")


def write_child_rollout(
    sessions_root, child_id, last_event_type, *, parent_id=THREAD_ID,
    usage_records=(), copied_records=(), metadata_fields=None, spawn_fields=None,
    first_record_epoch=NOW, day_dir=None,
):
    """A subagent rollout of THREAD_ID beside the session's own,
    ending in an event of last_event_type."""
    spawn = {"parent_thread_id": parent_id, **(spawn_fields or {})}
    source = {"subagent": {"thread_spawn": spawn}}
    metadata = {"id": child_id, "source": source, **(metadata_fields or {})}
    if copied_records:
        metadata["subagent_history_start_ordinal"] = len(copied_records) + 1
    records = [
        {"timestamp": iso_utc(first_record_epoch), "type": "session_meta",
         "payload": metadata},
        *copied_records,
        *usage_records,
        {"timestamp": iso_utc(NOW), "type": "event_msg",
         "payload": {"type": last_event_type}},
    ]
    day_dir = day_dir or sessions_root / "2026" / "11" / "27"
    rollout = day_dir / f"rollout-2026-11-27T11-00-00-{child_id}.jsonl"
    rollout.write_text("".join(json.dumps(record) + "\n" for record in records))
    return rollout


def render_with_children(tmp_path, state, last_event_types):
    server = load_server_with_fixed_clock(tmp_path)
    for number, last_event_type in enumerate(last_event_types):
        child_id = f"019b3c52-7e1a-7d44-8f0b-{number:012d}"
        write_child_rollout(tmp_path / "sessions", child_id, last_event_type)
    return flatten_text(server.build_widget_tree(state))


def child_usage_records(model, *, input_tokens, cached_tokens, output_tokens):
    counts = {
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_tokens,
        "output_tokens": output_tokens,
    }
    return [
        {"type": "turn_context", "payload": {"model": model}},
        {"type": "event_msg", "payload": {"type": "token_count", "info": {
            "total_token_usage": counts, "last_token_usage": counts,
        }}},
    ]


def fast_astra_usage_records(model="gpt-6.2-astra"):
    turn_id = "fast-astra-turn"
    return [
        {
            "timestamp": iso_utc(NOW),
            "type": "turn_context",
            "payload": {
                "turn_id": turn_id,
                "model": model,
                "service_tier": "priority",
                "prompt_cache_retention": "30m",
            },
        },
        {
            "timestamp": iso_utc(NOW),
            "type": "token_usage_record",
            "payload": {
                "turn_id": turn_id,
                "response_id": "astra-response",
                "usage": {
                    "input_tokens": 190_000,
                    "cached_input_tokens": 80_000,
                    "cache_write_input_tokens": 35_000,
                    "output_tokens": 4_321,
                    "total_tokens": 194_321,
                },
            },
        },
    ]


def write_resumed_session_history(sessions_root, thread_id):
    start_epoch = time.time() - 3 * 86400
    start_iso = iso_utc(start_epoch)
    start_day = datetime.fromtimestamp(start_epoch).date()
    day_dir = sessions_root / f"{start_day:%Y/%m/%d}"
    parent = write_rollout(sessions_root, thread_id, start_iso, day_dir=day_dir)
    message = json.dumps({
        "timestamp": start_iso,
        "type": "response_item",
        "payload": {
            "type": "message", "role": "assistant",
            "content": [{"type": "output_text", "text": "x" * 4096}],
        },
    }) + "\n"
    plan = {
        "timestamp": start_iso,
        "type": "event_msg",
        "payload": {
            "type": "token_count", "info": None,
            "rate_limits": {"limit_id": "codex", "plan_type": "plus"},
        },
    }
    with parent.open("a", encoding="utf-8") as stream:
        stream.writelines([message] * (21 * 1024**2 // len(message)))
        stream.write(json.dumps(plan) + "\n")
        for record in fast_astra_usage_records():
            stream.write(json.dumps(record) + "\n")
    write_child_rollout(
        sessions_root, str(uuid4()), "task_started",
        parent_id=thread_id, first_record_epoch=int(start_epoch + 60), day_dir=day_dir,
        spawn_fields={"agent_role": "reviewer"},
        usage_records=child_usage_records(
            "gpt-6.2-sol", input_tokens=90_000, cached_tokens=31_000, output_tokens=850,
        ),
    )
    for number in range(433):
        day = start_day + timedelta(days=number % 3)
        write_rollout(
            sessions_root, f"019b3c52-7e1a-7d44-8f0b-{number:012d}", start_iso,
            day_dir=sessions_root / f"{day:%Y/%m/%d}",
        )


def exchange_stdio_request(provider, request, budget_seconds, description):
    line = (json.dumps(request) + "\n").encode()
    started = time.monotonic()
    provider.stdin.write(line)
    provider.stdin.flush()
    reply = bytearray()
    budget_message = f"{description} exceeded {budget_seconds * 1000:.0f} ms"
    while not reply.endswith(b"\n"):
        remaining = budget_seconds - (time.monotonic() - started)
        assert remaining > 0, budget_message
        readable, _, _ = select([provider.stdout], [], [], remaining)
        assert readable, budget_message
        chunk = os.read(provider.stdout.fileno(), 65536)
        assert chunk, f"{description} ended before a complete reply"
        reply.extend(chunk)
    elapsed = time.monotonic() - started
    print(f"{description} took {elapsed * 1000:.1f} ms", flush=True)
    assert elapsed <= budget_seconds, budget_message
    decoded = json.loads(reply)
    assert decoded["id"] == request["id"]
    return decoded["result"]


def assert_resumed_hud(result):
    content = result["contents"][0]
    assert content["uri"] == STATUSLINE_URI
    tree = json.loads(content["text"])
    validate_ui_tree(tree, content["text"])
    text = flatten_text(tree)
    assert "⚠" not in text
    for expected in (
        "[Plus] GPT-6.2 Astra high", "Ctx 155.5k", "~$2.31 + ~$0.13",
        "⏱ 72h", "5h 17%", "7d 9%", "◐ 1 agent · reviewer",
    ):
        assert expected in text


def test_should_return_resumed_session_hud_within_800_ms_on_every_read(tmp_path):
    thread_id = str(uuid4())
    write_resumed_session_history(tmp_path / ".codex" / "sessions", thread_id)
    state = build_state()
    state["thread"]["id"] = thread_id
    del state["thread"]["usage"]["cost"]
    env = {key: value for key, value in os.environ.items() if key not in {"TMUX", "TMUX_PANE"}}
    env["HOME"] = str(tmp_path)
    with subprocess.Popen(
        [sys.executable, str(CLI_SCRIPT)], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    ) as provider:
        try:
            result = exchange_stdio_request(
                provider, {"jsonrpc": "2.0", "id": 0, "method": "initialize"},
                5, "Provider initialization",
            )
            assert result["serverInfo"]["name"] == "harness-statusline"
            for index in range(6):
                description = f"Warm HUD read {index}" if index else "Cold HUD read"
                result = exchange_stdio_request(provider, {
                    "jsonrpc": "2.0", "id": index + 1, "method": "resources/read",
                    "params": {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: state}},
                }, 0.8, description)
                assert_resumed_hud(result)
        finally:
            provider.kill()


def test_should_show_running_and_completed_subagent_cost_beside_the_parent_cost(
    tmp_path,
):
    server = load_server_with_fixed_clock(tmp_path)
    child_id = "019b3c52-7e1a-7d44-8f0b-000000000001"
    child_usage = child_usage_records(
        "gpt-6.2-sol", input_tokens=90_000, cached_tokens=31_000, output_tokens=850,
    )
    write_child_rollout(
        server.CODEX_SESSIONS_ROOT, child_id, "task_complete",
        usage_records=child_usage,
    )
    grandchild_usage = child_usage_records(
        "gpt-6.2-astra", input_tokens=78_000, cached_tokens=38_000, output_tokens=990,
    )
    grandchild_usage.append({"type": "response_item", "payload": "x" * 70_000})
    write_child_rollout(
        server.CODEX_SESSIONS_ROOT, "019b3c52-7e1a-7d44-8f0b-000000000002",
        "task_started", parent_id=child_id, usage_records=grandchild_usage,
    )
    write_child_rollout(
        server.CODEX_SESSIONS_ROOT, "019b3c52-7e1a-7d44-8f0b-000000000003",
        "task_complete", parent_id="019b3c52-7e1a-7d44-8f0b-000000000004",
        usage_records=child_usage,
    )

    first_line = flatten_text(server.build_widget_tree(STATE)).splitlines()[0]

    assert " · $1.37 + ~$0.50 · " in first_line


def test_should_price_only_the_subagents_own_calls_at_each_calls_model(tmp_path):
    server = load_server_with_fixed_clock(tmp_path)
    sessions_root = server.CODEX_SESSIONS_ROOT
    copied_records = child_usage_records(
        "gpt-6.2-astra", input_tokens=200_000, cached_tokens=31_000, output_tokens=850,
    )
    first_call = child_usage_records(
        "gpt-6.2-sol", input_tokens=90_000, cached_tokens=31_000, output_tokens=850,
    )
    rollout = write_child_rollout(
        sessions_root, "019b3c52-7e1a-7d44-8f0b-000000000001", "task_started",
        copied_records=copied_records, usage_records=first_call,
    )
    first_render = flatten_text(server.build_widget_tree(STATE)).splitlines()[0]
    assert " · $1.37 + ~$0.13 · " in first_render

    second_call = child_usage_records(
        "gpt-6.2-astra", input_tokens=78_000, cached_tokens=38_000, output_tokens=990,
    )
    info = second_call[1]["payload"]["info"]
    first_total = first_call[1]["payload"]["info"]["total_token_usage"]
    info["total_token_usage"] = {
        key: first_total[key] + value for key, value in info["last_token_usage"].items()
    }
    with rollout.open("a") as stream:
        for record in second_call:
            stream.write(json.dumps(record) + "\n")
    next_render = flatten_text(server.build_widget_tree(STATE)).splitlines()[0]
    assert " · $1.37 + ~$0.50 · " in next_render


@pytest.mark.parametrize(
    ("other_model", "suffix"),
    [(None, "+ ?"), ("gpt-6.2-sol", "+ ~$0.13 + ?")],
)
def test_should_mark_subagent_costs_incomplete_when_a_model_has_no_rate(
    tmp_path, other_model, suffix,
):
    server = load_server_with_fixed_clock(tmp_path)
    for index, model in enumerate((other_model, "gpt-with-no-known-price")):
        if model is None:
            continue
        usage = child_usage_records(
            model, input_tokens=90_000, cached_tokens=31_000, output_tokens=850,
        )
        write_child_rollout(
            server.CODEX_SESSIONS_ROOT, f"019b3c52-7e1a-7d44-8f0b-{index:012d}",
            "task_complete", usage_records=usage,
        )

    first_line = flatten_text(server.build_widget_tree(STATE)).splitlines()[0]

    assert f" · $1.37 {suffix} · " in first_line


def test_should_keep_priced_subagent_calls_on_both_sides_of_a_malformed_call(
    tmp_path,
):
    server = load_server_with_fixed_clock(tmp_path)
    first_call = child_usage_records(
        "gpt-6.2-sol", input_tokens=90_000, cached_tokens=31_000, output_tokens=850,
    )
    incomplete_call = {"type": "event_msg", "payload": {"type": "token_count", "info": {}}}
    last_call = child_usage_records(
        "gpt-6.2-astra", input_tokens=78_000, cached_tokens=38_000, output_tokens=990,
    )
    write_child_rollout(
        server.CODEX_SESSIONS_ROOT, "019b3c52-7e1a-7d44-8f0b-000000000001",
        "task_complete", usage_records=[*first_call, incomplete_call, *last_call],
    )

    first_line = flatten_text(server.build_widget_tree(STATE)).splitlines()[0]

    assert " · $1.37 + ~$0.50 + ? · " in first_line


@pytest.mark.parametrize(
    ("last_event_types", "agents_line"),
    [
        (["task_started", "task_started", "task_complete"], "◐ 2 agents"),
        (["task_started", "turn_aborted"], "◐ 1 agent"),
    ],
)
def test_should_show_the_running_subagent_count_beside_the_limits(
    tmp_path, last_event_types, agents_line,
):
    text = render_with_children(tmp_path, STATE, last_event_types)

    assert text == f"{LINE_ONE}\n{LINE_TWO} · {agents_line}"


def test_should_hide_the_agents_line_when_no_subagent_is_running_as_the_claude_hud_does(
    tmp_path,
):
    text = render_with_children(tmp_path, STATE, ["task_complete"])

    assert text == f"{LINE_ONE}\n{LINE_TWO}"


def test_should_list_running_direct_subagent_types_in_creation_order(tmp_path):
    server = load_server_with_fixed_clock(tmp_path)
    sessions_root = tmp_path / "sessions"
    child_ids = [f"019b3c52-7e1a-7d44-8f0b-{number:012d}" for number in range(6)]
    reviewer = write_child_rollout(
        sessions_root, child_ids[0], "task_started",
        first_record_epoch=NOW - 30,
        spawn_fields={"agent_role": "reviewer", "agent_nickname": "Curie"},
    )
    coder = write_child_rollout(
        sessions_root, child_ids[1], "task_started", first_record_epoch=NOW - 10,
        metadata_fields={
            "agent_role": "tdd-green-coder", "agent_nickname": "Euler",
            "timestamp": iso_utc(NOW - 60),
        },
        spawn_fields={"agent_role": "direct-coder"},
    )
    os.utime(reviewer, (NOW - 10, NOW - 10))
    os.utime(coder, (NOW, NOW))
    write_child_rollout(
        sessions_root, child_ids[2], "task_complete",
        metadata_fields={"agent_role": "spec-writer"},
    )
    write_child_rollout(
        sessions_root, child_ids[3], "task_started", parent_id=child_ids[0],
        metadata_fields={"agent_role": "plan-writer"},
    )
    write_child_rollout(
        sessions_root, child_ids[4], "task_started",
        metadata_fields={"agent_nickname": "Noether"},
    )
    write_child_rollout(
        sessions_root, child_ids[5], "task_started",
        metadata_fields={"agent_role": "tdd-green-coder"},
    )

    text = flatten_text(server.build_widget_tree(STATE))

    assert text.splitlines()[1] == f"{LINE_TWO} · ◐ 4 agents · tdd-green-coder · reviewer · tdd-green-coder"


def test_should_omit_types_that_cannot_fit_on_the_running_agents_line(tmp_path):
    server = load_server_with_fixed_clock(tmp_path)
    sessions_root = tmp_path / "sessions"
    roles = ("tdd-green-coder", "reviewer", "custom-" + "x" * 53)
    for number, role in enumerate(roles):
        child_id = f"019b3c52-7e1a-7d44-8f0b-{number:012d}"
        write_child_rollout(
            sessions_root, child_id, "task_started", first_record_epoch=NOW + number,
            metadata_fields={"agent_role": role},
        )

    text = flatten_text(server.build_widget_tree(STATE))

    assert text.splitlines()[1] == f"{LINE_TWO} · ◐ 3 agents · tdd-green-coder · reviewer · ..."


def write_scratchpad_tasklist(session_dir, markdown):
    tasklist = session_dir / "scratchpad" / "tasklist.md"
    tasklist.parent.mkdir(parents=True)
    tasklist.write_text(markdown, encoding="utf-8")


def tasklist_hud(tmp_path, markdown, *, thread_id=THREAD_ID, state=None, has_running_agent=False):
    server = load_server_with_fixed_clock(tmp_path)
    scratch_root = tmp_path / "codex"
    if state is None:
        state = build_state()
    if has_running_agent:
        write_child_rollout(
            server.CODEX_SESSIONS_ROOT, "019b3c52-7e1a-7d44-8f0b-000000000001", "task_started",
        )
    write_scratchpad_tasklist(scratch_root / thread_id, markdown)
    setattr(server, "CODEX_SCRATCH_ROOT", scratch_root)
    return flatten_text(server.build_widget_tree(state))


def test_should_show_durable_tasks_with_no_temporary_session(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    server = load_server_with_fixed_clock(tmp_path)
    monkeypatch.setattr(server, "CODEX_SCRATCH_ROOT", tmp_path / "temporary")
    tasklist = Path.home() / ".codex" / "tasks" / THREAD_ID / "tasklist.md"
    tasklist.parent.mkdir(parents=True)
    tasklist.write_text("### 1. [Task] Review the metrics\n", encoding="utf-8")

    text = flatten_text(server.build_widget_tree(build_state()))

    assert text.splitlines()[2:] == ["1 task (1 open, 0 done) · 1", "◻ 1. [Task] Review the metrics"]


@pytest.mark.parametrize("legacy", [False, True], ids=["canonical", "legacy"])
def test_should_keep_the_same_tasklist_after_the_workspace_changes(tmp_path, legacy):
    server = load_server_with_fixed_clock(tmp_path)
    scratch_root = tmp_path / "codex"
    setattr(server, "CODEX_SCRATCH_ROOT", scratch_root)
    tasklist_root = scratch_root / "-original-workspace" if legacy else scratch_root
    original = tasklist_root / THREAD_ID
    write_scratchpad_tasklist(original, "### 1. [Task] Continue this session\n")
    state = build_state()
    state["thread"]["workspace"] = {"cwd": "/new/workspace"}

    text = flatten_text(server.build_widget_tree(state))

    assert text.splitlines()[2:] == ["1 task (1 open, 0 done) · 1", "◻ 1. [Task] Continue this session"]
    if legacy:
        canonical = scratch_root / THREAD_ID
        assert canonical.is_symlink() and canonical.samefile(original)


@pytest.fixture
def codex_config_dir(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    from quality_metrics.python_test_selection import checkout_scripts_dir

    return checkout_scripts_dir().parent / "codex"


@pytest.mark.parametrize("legacy", [False, True], ids=["new session", "resumed legacy session"])
def test_should_prepare_the_session_scratchpad_before_the_first_turn(tmp_path, legacy, codex_config_dir):
    hooks_config = codex_config_dir / "hooks.json"
    startup_hooks = json.loads(hooks_config.read_text())["hooks"]["SessionStart"]
    commands = [hook["command"] for group in startup_hooks for hook in group["hooks"]]
    assert any(command.endswith("/scripts/codex_scratchpad.py --session-start") for command in commands)

    scratchpad = importlib.import_module("codex_scratchpad")
    root = tmp_path / "codex"
    original = root / "-original-workspace" / THREAD_ID / "scratchpad"
    if legacy:
        original.mkdir(parents=True)
        (original / "notes.md").write_text("## Findings\n", encoding="utf-8")
    source = "resume" if legacy else "startup"
    payload = {"session_id": THREAD_ID, "source": source, "cwd": "/new/workspace"}

    exit_code = scratchpad.main(["--session-start"], io.StringIO(json.dumps(payload)), root)

    canonical = root / THREAD_ID / "scratchpad"
    assert exit_code == 0 and canonical.is_dir()
    if legacy:
        assert canonical.samefile(original)
        assert (canonical / "notes.md").read_text(encoding="utf-8") == "## Findings\n"


def test_should_forward_the_tmux_location_to_the_statusline_provider(codex_config_dir):
    source_config = codex_config_dir / "config.toml"
    config = tomllib.loads(source_config.read_text(encoding="utf-8"))

    assert config["mcp_servers"]["harness-statusline"]["env_vars"] == ["TMUX", "TMUX_PANE"]


@pytest.mark.parametrize(
    ("parent_tty", "registered", "lookup_times_out"),
    [
        pytest.param("ttys001", True, False, id="local macOS"),
        pytest.param("?", False, False, id="daemon"),
        pytest.param("ttys002", False, False, id="other pane"),
        pytest.param("pts/1", True, False, id="local Linux"),
        pytest.param("ttys001", True, True, id="temporary tmux timeout"),
    ],
)
def test_should_register_the_displayed_thread_only_in_its_tmux_pane(
    tmp_path, monkeypatch, parent_tty, registered, lookup_times_out,
):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    server = load_server_with_fixed_clock(tmp_path)
    monkeypatch.setenv("TMUX", "/tmp/tmux-1000/default,40001,0")
    monkeypatch.setenv("TMUX_PANE", "%17")
    pane_tty = "/dev/pts/1" if parent_tty == "pts/1" else "/dev/ttys001"
    updates = []
    lookups = []
    now = 0
    monkeypatch.setattr(server, "time", SimpleNamespace(monotonic=lambda: now))

    def run(command, **kwargs):
        if command[0] == "ps":
            return subprocess.CompletedProcess(command, 0, f"{parent_tty} /usr/local/bin/codex\n")
        if command[1] == "display-message":
            lookups.append(command)
            if lookup_times_out and len(lookups) == 1:
                raise subprocess.TimeoutExpired(command, kwargs["timeout"])
            return subprocess.CompletedProcess(command, 0, f"{pane_tty}\n")
        if command[1] == "set-option":
            updates.append(command)
        return subprocess.CompletedProcess(command, 0, "")

    monkeypatch.setattr(subprocess, "run", run)
    resumed_thread = "019b3c52-7e1a-7d44-8f0b-000000000002"
    cwd = "/Users/brunoagostini/project folder"
    if lookup_times_out:
        state = build_state(thread={"id": THREAD_ID, "workspace": {"cwd": cwd}})
        params = {"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: state}}
        server.read_resource(params)
        server.read_resource(params)
        assert len(lookups) == 1
        assert not updates
        now = 3
    for thread_id in (THREAD_ID, THREAD_ID, resumed_thread):
        state = build_state(thread={"id": thread_id, "workspace": {"cwd": cwd}})
        server.read_resource({"uri": STATUSLINE_URI, "_meta": {STATE_META_KEY: state}})

    paths = [
        option
        for command in updates
        for option in command
        if option.endswith("/tasklist.md")
    ]
    assert paths == (
        [
            str(tmp_path / "home" / ".codex" / "tasks" / thread_id / "tasklist.md")
            for thread_id in (THREAD_ID, resumed_thread)
        ]
        if registered else []
    )
    if registered:
        assert all("%17" in command and "@codex_tasklist_owner" in command for command in updates)


def test_should_count_every_task_type_and_status_and_preview_the_oldest_in_progress_task(tmp_path):
    markdown = (
        "### 1. [#3][Task] Pending first\n\n"
        "### ◼ 2. [#12][Scout][Important] In progress first\n\n**Status**: in_progress\n\n"
        "### ✓ 3. [Reminder] Completed\n\n**Status**: completed\n\n"
        "### 4. [#17][Harness] In progress second\n\n**Status**: in progress\n\n"
        "### 5. [Reminder] Pending second\n\n**Status**: pending\n\n"
        "### 6. [Scout] Deferred\n\n**Status**: deferred\n\n"
        "### 7. [Task] Pending third\n\n**Status**: TODO\n\n"
        "### 8. [Follow-up] Pending fourth\n\n"
        "### 9. [Harness] Canceled\n\n**Status**: canceled\n\n"
        "### 10. [Task] Done\n\n**Status**: done\n"
        "### 11. [Task] Unknown\n\n**Status**: skipped\n"
        "### 12. [Task] Empty status\n\n**Status**:\n"
    )

    text = tasklist_hud(tmp_path, markdown, has_running_agent=True)

    assert text.splitlines() == [
        LINE_ONE,
        f"{LINE_TWO} · ◐ 1 agent",
        "12 tasks (6 open, 3 done, 3 other) · ◼ 12, ◼ 17, 3, 5 …",
        "◼ 2. [#12][Scout][Important] In progress first",
    ]


@pytest.mark.parametrize(
    ("pending_count", "completed_count", "summary"),
    [
        pytest.param(10, 11, "21 tasks (10 open, 11 done) · 1, 2, 3, 4 …", id="extra open tasks"),
        pytest.param(4, 1, "5 tasks (4 open, 1 done) · 1, 2, 3, 4", id="exactly four open tasks"),
        pytest.param(3, 0, "3 tasks (3 open, 0 done) · 1, 2, 3", id="only open tasks"),
        pytest.param(1, 0, "1 task (1 open, 0 done) · 1", id="one open task"),
    ],
)
def test_should_summarize_task_counts_and_limit_open_ids(tmp_path, pending_count, completed_count, summary):
    pending = (f"### {number}. [Task] Pending\n\n" for number in range(1, pending_count + 1))
    done = (
        f"### {number}. [Task] Completed\n\n**Status**: completed\n\n"
        for number in range(pending_count + 1, pending_count + completed_count + 1)
    )

    text = tasklist_hud(tmp_path, "".join((*pending, *done)))

    assert text.splitlines()[2:] == [summary, "◻ 1. [Task] Pending"]


def test_should_preserve_task_rows_when_limits_and_agents_are_absent(tmp_path):
    state = build_state(account={})

    text = tasklist_hud(tmp_path, "### 1. [Task] Pending\n", state=state)

    assert text.splitlines() == [LINE_ONE, "", "1 task (1 open, 0 done) · 1", "◻ 1. [Task] Pending"]


def test_should_show_the_total_without_a_preview_when_every_task_has_an_unknown_status(tmp_path):
    text = tasklist_hud(tmp_path, "### 1. [Harness] Deferred\n\n**Status**: deferred\n")

    assert text.splitlines()[2:] == ["1 task (0 open, 0 done, 1 other)"]


def test_should_count_a_canceled_task_as_done_and_preview_it_struck_through(tmp_path):
    text = tasklist_hud(tmp_path, "### ✓ 1. [#1][Spike] Try the fcntl lock\n\n**Status**: canceled\n")

    assert text.splitlines()[2:] == [
        "1 task (0 open, 1 done)",
        completed_task_row("1. [#1][Spike] Try the fcntl lock"),
    ]


@pytest.mark.parametrize(
    ("thread_id", "markdown"),
    [
        pytest.param(THREAD_ID, "# Tasklist\n", id="no task headings"),
        pytest.param(
            "019b3c52-7e1a-7d44-8f0b-000000000002",
            "### 1. [Task] Other session's pending work\n",
            id="own tasklist missing",
        ),
    ],
)
def test_should_hide_the_tasklist_when_this_thread_has_no_task_entries(tmp_path, thread_id, markdown):
    text = tasklist_hud(tmp_path, markdown, thread_id=thread_id)

    assert text == f"{LINE_ONE}\n{LINE_TWO}"


def test_should_hide_the_tasklist_when_no_thread_is_reported():
    server = load_server_module()

    assert server.read_tasklist({}) is None


def test_should_prefer_pending_to_completed_regardless_of_creation_order(tmp_path):
    markdown = (
        "### 1. [Task] First completed\n\n**Status**: done\n\n"
        "### 2. [Task] Pending\n\n"
        "### 3. [Task] Second completed\n\n**Status**: completed\n\n"
        "### 4. [Task] Third completed\n\n**Status**: completed\n\n"
        "### 5. [Task] Fourth completed\n\n**Status**: completed\n"
    )

    text = tasklist_hud(tmp_path, markdown)

    assert text.splitlines()[2:] == [
        "5 tasks (1 open, 4 done) · 2",
        "◻ 2. [Task] Pending",
    ]


def test_should_show_the_oldest_completed_task_when_there_are_no_open_tasks(tmp_path):
    markdown = (
        "### ✓ 1. [Task] First completed\n\n**Status**: done\n\n"
        "### 2. [Task] Second completed\n\n**Status**: completed\n"
    )

    text = tasklist_hud(tmp_path, markdown)

    assert text.splitlines()[2:] == ["2 tasks (0 open, 2 done)", completed_task_row("1. [Task] First completed")]


@pytest.mark.parametrize(
    ("file_marker", "status_line"),
    [
        pytest.param("✓", "", id="completed marker with no status"),
        pytest.param("◼", "\n**Status**: pending\n", id="in-progress marker with pending status"),
    ],
)
def test_should_show_pending_when_a_heading_marker_disagrees_with_status(tmp_path, file_marker, status_line):
    markdown = f"### {file_marker} 1. [#17][Task] Review the changes\n{status_line}"

    text = tasklist_hud(tmp_path, markdown)

    assert text.splitlines()[2:] == [
        "1 task (1 open, 0 done) · 17",
        "◻ 1. [#17][Task] Review the changes",
    ]


def test_should_jump_to_the_in_progress_heading_when_it_has_a_marker(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    tasklist = importlib.import_module("codex_tasklist")
    markdown = (
        "# Tasklist\n\n"
        "### ✓ 1. [Task] Completed\n**Status**: completed\n\n"
        "### 2. [Task] Pending\n\n"
        "### ◼ 3. [#17][Task] In progress\n**Status**: in_progress\n"
    )

    target_line = tasklist.first_task_line(markdown)

    assert target_line == 8


def completed_task_row(heading):
    return "✔ " + "".join(f"{char}\u0336" for char in heading)


@pytest.mark.parametrize("status", ["pending", "completed"])
def test_should_truncate_a_long_task_heading_to_one_short_row(tmp_path, status):
    title = "Harden tasklist rendering " + "x" * 120
    expected_heading = "1. [Task] Harden tasklist rendering " + "x" * 41 + "…"

    text = tasklist_hud(tmp_path, f"### 1. [Task] {title}\n\n**Status**: {status}\n")

    expected_row = completed_task_row(expected_heading) if status == "completed" else f"◻ {expected_heading}"
    assert text.splitlines()[3:] == [expected_row]


def state_without_thread_id():
    state = build_state()
    del state["thread"]["id"]
    return state


@pytest.mark.parametrize(
    ("state", "session_start"),
    [
        pytest.param(STATE, None, id="no rollout holds the thread id"),
        pytest.param(state_without_thread_id(), NOW, id="Codex sends no thread id"),
    ],
)
def test_should_show_agents_n_a_when_the_session_rollout_cannot_be_found(
    tmp_path, state, session_start,
):
    text = render_text(tmp_path, state, session_start=session_start)

    assert text.split("\n")[1] == f"{LINE_TWO} · ◐ agents n/a"


@pytest.mark.parametrize("model", ["gpt-6.2-astra", "gpt-6.3-astra"])
def test_should_prefix_an_estimated_cost_with_a_tilde_and_color_it_green(tmp_path, model):
    state = subscription_state()
    state["thread"]["model"]["id"] = model
    leaves = colored_leaves(render(tmp_path, state))

    assert ("~$7.44", "green") in leaves


@pytest.mark.parametrize(
    ("astra_model", "include_sol", "session_cost"),
    [
        ("gpt-6.2-astra", True, "~$2.44"),
        ("gpt-6.3-astra", True, "~$2.44"),
        ("gpt-6.3-astra", False, "~$2.31"),
    ],
)
def test_should_estimate_session_and_subagent_costs_at_the_rates_of_each_model_used(
    tmp_path, astra_model, include_sol, session_cost,
):
    server = load_server_with_fixed_clock(tmp_path)
    rollout = server.codex_subagents.find_thread_rollout(server.CODEX_SESSIONS_ROOT, THREAD_ID)
    standard_sol = child_usage_records(
        "gpt-6.2-sol", input_tokens=90_000, cached_tokens=31_000, output_tokens=850,
    )
    with rollout.open("a") as stream:
        parent_usage = standard_sol if include_sol else []
        for record in [*parent_usage, *fast_astra_usage_records(astra_model)]:
            stream.write(json.dumps(record) + "\n")
    write_child_rollout(
        server.CODEX_SESSIONS_ROOT, "019b3c52-7e1a-7d44-8f0b-000000000001",
        "task_complete", usage_records=standard_sol,
    )
    state = subscription_state()
    state["thread"]["model"]["id"] = astra_model

    tree = server.build_widget_tree(state)
    first_line = flatten_text(tree).splitlines()[0]

    assert f" · {session_cost} + ~$0.13 · " in first_line
    assert (session_cost, "green") in colored_leaves(tree)


def test_should_exclude_copied_usage_when_the_hud_belongs_to_a_forked_subagent(tmp_path):
    server = load_server_with_fixed_clock(tmp_path)
    child_id = "019b3c52-7e1a-7d44-8f0b-000000000001"
    copied_usage = child_usage_records(
        "gpt-6.2-astra", input_tokens=90_000, cached_tokens=31_000, output_tokens=850,
    )
    write_child_rollout(
        server.CODEX_SESSIONS_ROOT, child_id, "task_complete",
        copied_records=copied_usage, usage_records=fast_astra_usage_records(),
    )
    state = subscription_state()
    state["thread"]["id"] = child_id

    leaves = colored_leaves(server.build_widget_tree(state))

    assert ("~$2.31", "green") in leaves


def test_should_display_a_subagent_fast_tier_cost_as_an_estimate(tmp_path):
    server = load_server_with_fixed_clock(tmp_path)
    write_child_rollout(
        server.CODEX_SESSIONS_ROOT, "019b3c52-7e1a-7d44-8f0b-000000000001",
        "task_complete", usage_records=fast_astra_usage_records(),
    )

    first_line = flatten_text(server.build_widget_tree(STATE)).splitlines()[0]

    assert " · $1.37 + ~$2.31 · " in first_line


def test_should_prefer_the_cost_codex_reports_over_an_estimate_and_print_no_tilde(
    tmp_path,
):
    server = load_server_with_fixed_clock(tmp_path)
    rollout = server.codex_subagents.find_thread_rollout(server.CODEX_SESSIONS_ROOT, THREAD_ID)
    with rollout.open("a") as stream:
        for record in fast_astra_usage_records():
            stream.write(json.dumps(record) + "\n")
    state = subscription_state()
    state["thread"]["usage"]["cost"] = {"total_cost_usd": 0.35}

    first_line = flatten_text(server.build_widget_tree(state)).splitlines()[0]

    assert " · $0.35 · " in first_line
    assert "~" not in first_line


def test_should_show_a_cost_of_n_a_when_the_model_has_no_known_price(tmp_path):
    state = subscription_state()
    state["thread"]["model"]["id"] = "gpt-9-unreleased"

    first_line = first_line_of(tmp_path, state)

    assert " · $n/a · " in first_line


def test_should_show_a_cost_of_n_a_when_codex_names_no_model_id_to_price(tmp_path):
    state = subscription_state()
    del state["thread"]["model"]["id"]

    first_line = first_line_of(tmp_path, state)

    assert " · $n/a · " in first_line


def test_should_fill_the_5h_slot_only_with_a_window_of_exactly_300_minutes(tmp_path):
    five_hours_and_a_minute = {
        "used_percent": 20.0,
        "window_minutes": 301,
        "resets_at": FIVE_HOUR_RESET,
    }

    second_line = render_second_line(tmp_path, five_hours_and_a_minute, None)

    assert second_line.startswith("301m 20% ")
