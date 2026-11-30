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
import os
import re
import sys
import threading
import time
import tomllib
from functools import lru_cache
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import codex_subagents
from codex_scratchpad import CODEX_SCRATCH_ROOT, reuse_legacy_scratchpad, scratchpad_path
from codex_tasklist import (
    PANE_OWNER_OPTION,
    PANE_TASKLIST_OPTION,
    codex_process_tty,
    pane_command_output,
    tasklist_preview_rows,
)

USAGE = "usage: run-codex-statusline-server.py [--help]  (JSON-RPC over stdio)"
STATE_META_KEY = "com.openai/codex-statusline-state"
NOT_AVAILABLE = "n/a"

# Replaces a widget's text when its reader raised or ran out
# of time.
WARNING_MARK = "⚠"
WARNING_COLOR = "yellow"
MODEL_COLOR = "cyan"
COST_COLOR = "green"
JSON_MIME_TYPE = "application/json"
JSONRPC_VERSION = "2.0"
METHOD_NOT_FOUND = -32601
SERVER_NAME = "harness-statusline"
SERVER_VERSION = "1.0.0"
DEFAULT_PROTOCOL_VERSION = "2025-06-18"

# Same name as `tool` in config.toml's status_line_provider.
STATUSLINE_TOOL_NAME = "statusline"
STATUSLINE_URI = "ui://harness/statusline"

# Codex's ui_tree.rs byte caps (rust-v0.172.0); a widget reply
# past either is replaced by a warning.
MAX_TREE_BYTES = 64 * 1024
MAX_TEXT_BYTES = 16 * 1024

# Codex drops a read reply after 1 s and blanks the whole footer
# (tui/src/chatwidget/statusline_reader.rs, rust-v0.172.0).
#
# The 0.3 s left covers the post-deadline reply work, about
# 1 ms, plus the stdio round trip, so a slow widget shows only
# its own warning.
WIDGET_DEADLINE_SECONDS = 0.7

# Sits beside scripts/ in configs/ai-docs/agents-cli.
ADVISOR_AGENT_PATH = SCRIPTS_DIR.parent / "codex/agents/custom-advisor.toml"
CODEX_SYSTEM_CONFIG_PATH = Path("/etc/codex/config.toml")

# Claude's HUD layout: widgets in a group share a space, groups
# share " · ", and each inner list is one footer line.
#
# Codex's status-line state omits the subscription plan.
# Rollout token-count events carry it in their rate limits.
# Spend limit and extra usage are absent from the HUD.
#
# Duration is kept although the state has no start-time field:
# it is read from the session's rollout file instead.
WIDGET_LAYOUT = [
    [
        ("subscription plan", "model", "effort", "advisor"),
        ("context",),
        ("cost", "subagent cost"),
        ("duration",),
    ],
    [("short limit",), ("long limit",), ("agents",)],
    [("tasklist",)],
]
WIDGET_LABELS = [
    label
    for line in WIDGET_LAYOUT
    for group in line
    for label in group
]
GROUP_SEPARATOR = " · "
WIDGET_SEPARATOR = " "
LINE_SEPARATOR = "\n"

BAR_CELLS = 10
BAR_FILLED = "▓"
BAR_EMPTY = "░"
BAR_CURSOR = "│"
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
SECONDS_PER_HOUR = SECONDS_PER_MINUTE * MINUTES_PER_HOUR
DURATION_ICON = "⏱"
AGENTS_ICON = "◐"
HUD_LINE_MAX_CHARACTERS = 80
AGENTS_ELLIPSIS = "..."
TMUX_REGISTRATION_RETRY_SECONDS = 2
ESTIMATE_MARK = "~"
FIVE_HOUR_WINDOW_MINUTES = 300

# Codex writes one rollout file per thread, named
# sessions/YYYY/MM/DD/rollout-<timestamp>-<thread id>.jsonl, and
# every line carries a top-level "timestamp"
# (usage_report_codex.py reads the same layout).
CODEX_SESSIONS_ROOT = Path.home() / ".codex" / "sessions"

# Labels mirror Codex's /status subscription display.
# https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/tui/src/subscription.rs
SUBSCRIPTION_PLAN_LABELS = {
    "free": "Free",
    "go": "Go",
    "plus": "Plus",
    "pro": "Pro 200",
    "prolite": "Pro 100",
    "promax": "Pro 500",
    "team": "Business",
    "self_serve_business_usage_based": "Business",
    "self_serve_business_prolite": "Business Premium",
    "business": "Enterprise",
    "ent26": "Enterprise",
    "enterprise": "Enterprise",
    "enterprise_cbp_usage_based": "Enterprise",
    "enterprise_cbp_automation": "Enterprise (Automation)",
    "edu": "Edu",
    "edu_plus": "Edu Plus",
    "edu_pro": "Edu Pro",
    "sci": "Academic Researchers",
    "sci_plus": "Academic Researchers Plus",
}

# USD per 1M tokens: (input, cached input, output), standard
# tier, up to 272K input tokens. Read from
# https://developers.openai.com/api/docs/pricing on 2026-11-27.
#
# That page prices no cache writes, so the estimate bills them
# as plain input, and it lists a higher rate past 272K input
# tokens that the estimate ignores.
MODEL_PRICES_PER_MILLION_USD = {
    "gpt-6.2-astra": (8.00, 0.40, 40.00),
    "gpt-6.2-sol": (2.00, 0.10, 10.00),
    "gpt-6-astra": (10.00, 1.00, 50.00),
    "gpt-6.1-sol": (2.00, 0.10, 10.00),
    "gpt-6.1-terra": (1.00, 0.05, 5.00),
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-6-sol": (2.00, 0.20, 10.00),
    "gpt-5.6-sol": (4.00, 0.40, 20.00),
    "gpt-5.6-terra": (2.00, 0.20, 12.00),
    "gpt-5.6-luna": (0.20, 0.02, 1.20),
    "gpt-5.5": (5.00, 0.50, 30.00),
    "gpt-5.4": (2.50, 0.25, 15.00),
    "gpt-5.4-mini": (0.75, 0.075, 4.50),
    "gpt-5.4-nano": (0.20, 0.02, 1.25),
}
MINUTES_PER_DAY = 24 * 60
TOKENS_PER_THOUSAND = 1_000
TOKENS_PER_MILLION = 1_000_000


def current_time():
    return time.time()


def plain_span(text):
    return (text, None)


def plan_type_from_record(line):
    if b'"plan_type"' not in line:
        return None
    try:
        record = json.loads(line)
        payload = record["payload"]
        if record["type"] != "event_msg" or payload["type"] != "token_count":
            return None
        plan_type = payload["rate_limits"]["plan_type"]
    except (KeyError, TypeError, ValueError):
        return None
    return plan_type if isinstance(plan_type, str) and plan_type else None


class RolloutPlan:
    def __init__(self):
        self.offset = 0
        self.plan_type = None
        self.lock = threading.Lock()

    def read_appended_records(self, stream):
        with self.lock:
            if os.fstat(stream.fileno()).st_size < self.offset:
                self.offset = 0
                self.plan_type = None
            stream.seek(self.offset)
            while (line := stream.readline()).endswith(b"\n"):
                self.plan_type = plan_type_from_record(line) or self.plan_type
                self.offset += len(line)
            return self.plan_type


@lru_cache(maxsize=16)
def cached_rollout_plan(path, device, inode):
    return RolloutPlan()


def read_subscription_plan(state):
    thread_id = state.get("thread", {}).get("id")
    if not isinstance(thread_id, str):
        return None
    rollout = codex_subagents.find_thread_rollout(CODEX_SESSIONS_ROOT, thread_id)
    if rollout is None:
        return None
    try:
        with rollout.open("rb") as stream:
            file = os.fstat(stream.fileno())
            plan = cached_rollout_plan(rollout, file.st_dev, file.st_ino)
            plan_type = plan.read_appended_records(stream)
    except OSError:
        return None
    if plan_type is None:
        return None
    label = SUBSCRIPTION_PLAN_LABELS.get(plan_type, "Unknown")
    return [plain_span(f"[{label}]")]


def read_model(state):
    model = state.get("thread", {}).get("model", {})
    name = model.get("display_name")
    return [(name, MODEL_COLOR)] if name else None


def read_effort(state):
    model = state.get("thread", {}).get("model", {})
    effort = model.get("reasoning_level")
    return [plain_span(effort)] if effort else None


def read_advisor(state):
    """The agent file's `model`, or nothing without one."""
    if not ADVISOR_AGENT_PATH.is_file():
        return None
    with ADVISOR_AGENT_PATH.open("rb") as agent_file:
        model = tomllib.load(agent_file).get("model")
    return [plain_span(model)] if isinstance(model, str) and model else None


def format_token_count(tokens):
    if tokens >= TOKENS_PER_MILLION:
        return f"{tokens / TOKENS_PER_MILLION:.1f}M"
    if tokens >= TOKENS_PER_THOUSAND:
        return f"{tokens / TOKENS_PER_THOUSAND:.1f}k"
    return str(tokens)


def read_context(state):
    context = state.get("thread", {}).get("usage", {}).get("context", {})
    used_tokens = context.get("used_tokens")
    displayed_percentage = context.get("used_percentage")
    parts = ["Ctx"]
    if used_tokens is not None:
        parts.append(format_token_count(used_tokens))
        compact_limit = read_system_compaction_limit()
        if compact_limit is not None:
            displayed_percentage = 100 * used_tokens / compact_limit
    if displayed_percentage is not None:
        parts.append(f"{round(displayed_percentage)}%")
    return [plain_span(" ".join(parts))] if len(parts) > 1 else None


def read_system_compaction_limit():
    try:
        with CODEX_SYSTEM_CONFIG_PATH.open("rb") as config_file:
            limit = tomllib.load(config_file).get("model_auto_compact_token_limit")
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    return limit if type(limit) is int and limit > 0 else None


def estimate_cost_usd(model_id, token_counts):
    """None when the model has no known price."""
    prices = MODEL_PRICES_PER_MILLION_USD.get(model_id)
    if prices is None:
        return None
    input_price, cached_price, output_price = prices
    cached_tokens = token_counts["cache_read_input_tokens"]
    uncached_tokens = token_counts["total_input_tokens"] - cached_tokens
    cost_micros = (
        uncached_tokens * input_price
        + cached_tokens * cached_price
        + token_counts["output_tokens"] * output_price
    )
    return cost_micros / TOKENS_PER_MILLION


def read_session_cost(state):
    """The cost Codex reports, else a `~` estimate from token
    counts, else `$n/a` for a model with no known price."""
    thread = state.get("thread", {})
    usage = thread.get("usage", {})
    total_cost_usd = usage.get("cost", {}).get("total_cost_usd")
    if total_cost_usd is not None:
        return [(f"${total_cost_usd:.2f}", COST_COLOR)]
    token_counts = usage.get("total")
    if not token_counts:
        return None
    estimate = estimate_cost_usd(thread.get("model", {}).get("id"), token_counts)
    if estimate is None:
        return [(f"${NOT_AVAILABLE}", COST_COLOR)]
    return [(f"{ESTIMATE_MARK}${estimate:.2f}", COST_COLOR)]


def read_subagent_cost(state):
    thread_id = state.get("thread", {}).get("id")
    if not isinstance(thread_id, str):
        return None
    usages = codex_subagents.descendant_token_counts(
        sessions_root=CODEX_SESSIONS_ROOT, parent_thread_id=thread_id, now_epoch=current_time(),
    )
    total = 0
    is_partial = False
    for usage in usages:
        if usage is None:
            is_partial = True
            continue
        model, (input_tokens, cached_tokens, output_tokens) = usage
        if input_tokens == output_tokens == 0:
            continue
        estimate = estimate_cost_usd(model, {
            "total_input_tokens": input_tokens,
            "cache_read_input_tokens": cached_tokens,
            "output_tokens": output_tokens,
        })
        if estimate is None:
            is_partial = True
        else:
            total += estimate
    amount = f"{total:.2f}"
    if amount == "0.00":
        return [plain_span("+ ?")] if is_partial else None
    mark = ESTIMATE_MARK if is_partial else ""
    return [plain_span(f"+ {mark}${amount}")]


def read_rollout_start_epoch(thread_id):
    """Epoch of the first line of the thread's rollout file, or
    None when there is no such file or no usable timestamp."""
    rollout = codex_subagents.find_thread_rollout(CODEX_SESSIONS_ROOT, thread_id)
    if rollout is None:
        return None
    try:
        return codex_subagents.read_start_epoch(rollout)
    except OSError:
        return None


def read_session_duration(state):
    """Whole hours since the session began, floored as the
    Claude HUD floors them; n/a without a known start."""
    thread_id = state.get("thread", {}).get("id")
    start_epoch = None
    if isinstance(thread_id, str):
        start_epoch = read_rollout_start_epoch(thread_id)
    if start_epoch is None:
        return [plain_span(f"{DURATION_ICON} {NOT_AVAILABLE}")]
    elapsed_seconds = max(0, int(current_time() - start_epoch))
    return [plain_span(f"{DURATION_ICON} {elapsed_seconds // SECONDS_PER_HOUR}h")]


def read_running_agents(state):
    thread_id = state.get("thread", {}).get("id")
    running = None
    if isinstance(thread_id, str):
        running = codex_subagents.running_child_roles(
            sessions_root=CODEX_SESSIONS_ROOT,
            parent_thread_id=thread_id,
            now_epoch=current_time(),
        )
    if running is None:
        return [plain_span(f"{AGENTS_ICON} agents {NOT_AVAILABLE}")]
    if not running:
        return None
    return [plain_span(format_running_agents(running))]


def format_running_agents(running_roles):
    count = len(running_roles)
    noun = "agent" if count == 1 else "agents"
    count_text = f"{AGENTS_ICON} {count} {noun}"
    roles = [role for role in running_roles if role is not None]
    full_line = GROUP_SEPARATOR.join([count_text, *roles])
    if len(full_line) <= HUD_LINE_MAX_CHARACTERS:
        return full_line

    line = count_text
    suffix = f"{GROUP_SEPARATOR}{AGENTS_ELLIPSIS}"
    for role in roles:
        next_line = f"{line}{GROUP_SEPARATOR}{role}"
        if len(next_line) + len(suffix) > HUD_LINE_MAX_CHARACTERS:
            break
        line = next_line
    return f"{line}{suffix}"


def tasklist_path(state):
    thread_id = state.get("thread", {}).get("id")
    scratchpad = scratchpad_path(thread_id, CODEX_SCRATCH_ROOT)
    return scratchpad / "tasklist.md" if scratchpad is not None else None


def read_tasklist(state):
    tasklist = tasklist_path(state)
    if tasklist is None:
        return None
    try:
        reuse_legacy_scratchpad(tasklist.parent)
        markdown = tasklist.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError:
        return warning_spans("tasklist")

    rows = tasklist_preview_rows(markdown)
    return [plain_span(LINE_SEPARATOR.join(rows))] if rows else None


class TasklistPaneRegistration:
    def __init__(self):
        self.path = None
        self.codex_pane = None
        self.retry_at = 0.0
        self.disabled = False

    def local_codex_pane(self):
        pane = os.environ.get("TMUX_PANE", "")
        if not os.environ.get("TMUX") or not re.fullmatch(r"%[0-9]+", pane):
            self.disabled = True
            return None

        # A daemon can inherit a stale pane ID.
        pid = str(os.getppid())
        tty = pane_command_output(["tmux", "display-message", "-p", "-t", pane, "#{pane_tty}"])
        process_tty = codex_process_tty(pid)
        if tty is None or process_tty is None:
            return None
        if not tty or tty != process_tty:
            self.disabled = True
            return None
        return pane, pid

    def publish(self, path):
        now = time.monotonic()
        if self.disabled or path is None or path == self.path or now < self.retry_at:
            return
        if self.codex_pane is None:
            self.codex_pane = self.local_codex_pane()
        if self.codex_pane is None:
            self.retry_at = now + TMUX_REGISTRATION_RETRY_SECONDS
            return
        pane, pid = self.codex_pane
        set_option = ["set-option", "-p", "-t", pane]
        result = pane_command_output([
            "tmux", *set_option, PANE_TASKLIST_OPTION, str(path),
            ";", *set_option, PANE_OWNER_OPTION, pid,
        ])
        if result is not None:
            self.path = path
        else:
            self.retry_at = now + TMUX_REGISTRATION_RETRY_SECONDS


TASKLIST_REGISTRATION = TasklistPaneRegistration()


def find_rate_limit_snapshot(state):
    """Codex's own snapshot, or None when there is none."""
    snapshots = state.get("account", {}).get("rate_limits")
    if not isinstance(snapshots, list) or not snapshots:
        return None
    codex_snapshots = [
        snapshot for snapshot in snapshots
        if snapshot.get("limit_id") == "codex"
    ]
    return (codex_snapshots or snapshots)[0]


def format_countdown(seconds_left):
    minutes_left = max(0, int(seconds_left)) // SECONDS_PER_MINUTE
    days, minutes_of_day = divmod(minutes_left, MINUTES_PER_DAY)
    hours, minutes = divmod(minutes_of_day, MINUTES_PER_HOUR)
    parts = []
    if days:
        parts.append(f"{days}d")
    if days or hours:
        parts.append(f"{hours}hr")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def format_usage_bar(used_percent, elapsed_fraction):
    """Fill shows usage; the cursor shows elapsed time."""
    filled_cells = min(BAR_CELLS, round(used_percent * BAR_CELLS / 100))
    cursor_cell = None
    if elapsed_fraction is not None:
        cursor_cell = min(BAR_CELLS - 1, max(0, int(elapsed_fraction * BAR_CELLS)))
    cells = []
    for cell in range(BAR_CELLS):
        if cell == cursor_cell:
            cells.append(BAR_CURSOR)
        else:
            cells.append(BAR_FILLED if cell < filled_cells else BAR_EMPTY)
    return "".join(cells)


def format_window_length(window_minutes):
    """Compact duration: 300 -> 5h, 10080 -> 7d, 1440 -> 1d."""
    if window_minutes % MINUTES_PER_DAY == 0:
        return f"{window_minutes // MINUTES_PER_DAY}d"
    if window_minutes % MINUTES_PER_HOUR == 0:
        return f"{window_minutes // MINUTES_PER_HOUR}h"
    return f"{window_minutes}m"


def format_usage_window(window):
    """Raises ValueError when the window has no length, so the
    widget shows a warning rather than a guessed label."""
    used_percent = window["used_percent"]
    resets_at = window.get("resets_at")
    window_minutes = window.get("window_minutes")
    if not window_minutes:
        raise ValueError("rate-limit window carries no window_minutes")
    text = f"{format_window_length(window_minutes)} {round(used_percent)}%"
    if resets_at is None:
        return text
    seconds_left = resets_at - current_time()
    window_seconds = window_minutes * SECONDS_PER_MINUTE
    elapsed_fraction = 1 - seconds_left / window_seconds
    bar = format_usage_bar(used_percent, elapsed_fraction)
    return f"{text} {bar} in {format_countdown(seconds_left)}"


def order_windows_shortest_first(snapshot):
    """Present windows, shortest first, as the Claude HUD shows
    them. When any window has no length, keep Codex's own order
    so the lengthless one warns in its own slot."""
    windows = [
        window
        for window in (
            snapshot.get("primary_limit"), snapshot.get("secondary_limit")
        )
        if window is not None
    ]
    if all(window.get("window_minutes") for window in windows):
        return sorted(windows, key=lambda window: window["window_minutes"])
    return windows


def select_slot_window(windows, position):
    """Slot 0 takes only a window of exactly 300 minutes, slot 1
    the shortest other one.

    When any window has no length, none can be told from the 5h
    one, so Codex's own order decides and the lengthless one
    warns in its slot."""
    if not all(window.get("window_minutes") for window in windows):
        return windows[position] if position < len(windows) else None
    five_hour = [
        window for window in windows
        if window["window_minutes"] == FIVE_HOUR_WINDOW_MINUTES
    ]
    others = [
        window for window in windows
        if window["window_minutes"] != FIVE_HOUR_WINDOW_MINUTES
    ]
    slot_windows = [five_hour[:1], others[:1]][position]
    return slot_windows[0] if slot_windows else None


def read_usage_window(state, position):
    snapshot = find_rate_limit_snapshot(state)
    windows = order_windows_shortest_first(snapshot) if snapshot else []
    window = select_slot_window(windows, position)
    if window is not None:
        return [plain_span(format_usage_window(window))]
    return None


def read_shorter_window_usage(state):
    return read_usage_window(state, 0)


def read_longer_window_usage(state):
    return read_usage_window(state, 1)


# A reader returns the widget's (text, color) spans, or None
# when Codex sends no value for it, so the widget is dropped
# instead of printing n/a.
WIDGET_READERS = {
    "subscription plan": read_subscription_plan,
    "model": read_model,
    "effort": read_effort,
    "advisor": read_advisor,
    "context": read_context,
    "cost": read_session_cost,
    "subagent cost": read_subagent_cost,
    "duration": read_session_duration,
    "agents": read_running_agents,
    "tasklist": read_tasklist,
    "short limit": read_shorter_window_usage,
    "long limit": read_longer_window_usage,
}


def warning_spans(label):
    return [(f"{WARNING_MARK} {label}", WARNING_COLOR)]


def read_widget_spans(label, state):
    try:
        return WIDGET_READERS[label](state) or []
    except (KeyError, TypeError, ValueError, AttributeError):
        return warning_spans(label)


def span_node(span):
    text, color = span
    if color is None:
        return text
    return {"type": "text", "props": {"color": color}, "children": [text]}


def text_node(children):
    return {"type": "text", "children": children}


def collect_text(node):
    if isinstance(node, str):
        return node
    return "".join(collect_text(child) for child in node["children"])


def exceeds_ui_caps(node):
    """True when a text node passes a ui_tree.rs byte cap.

    A widget reply is a few flat text nodes, so the node-count
    and depth caps cannot be reached.
    """
    text_bytes = len(collect_text(node).encode())
    return (
        len(json.dumps(node).encode()) > MAX_TREE_BYTES
        or text_bytes > MAX_TEXT_BYTES
    )


def read_widget_within_caps(label, state):
    spans = read_widget_spans(label, state)
    if exceeds_ui_caps(text_node([span_node(span) for span in spans])):
        return warning_spans(label)
    return spans


def join_spans(span_lists, separator):
    joined = []
    for spans in span_lists:
        if joined:
            joined.append(plain_span(separator))
        joined.extend(spans)
    return joined


def layout_line(line, spans_by_label):
    groups = []
    for group in line:
        widget_spans = [spans_by_label[label] for label in group]
        groups.append(join_spans(
            [spans for spans in widget_spans if spans], WIDGET_SEPARATOR
        ))
    return join_spans([group for group in groups if group], GROUP_SEPARATOR)


def build_widget_tree(state, deadline_seconds=WIDGET_DEADLINE_SECONDS):
    """Run every widget in its own thread, sharing one deadline.

    A widget still running at the deadline shows a warning; its
    daemon thread is left behind so the reply is not held up.
    """
    results = {}

    def run_widget(label):
        results[label] = read_widget_within_caps(label, state)

    threads = [
        threading.Thread(target=run_widget, args=(label,), daemon=True)
        for label in WIDGET_LABELS
    ]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + deadline_seconds
    for thread in threads:
        thread.join(max(0, deadline - time.monotonic()))
    spans_by_label = {
        label: results[label] if label in results else warning_spans(label)
        for label in WIDGET_LABELS
    }
    metrics, usage_and_agents, tasklist = [layout_line(line, spans_by_label) for line in WIDGET_LAYOUT]
    if tasklist and not usage_and_agents:
        usage_and_agents = [plain_span("")]
    lines = (metrics, usage_and_agents, tasklist)
    children = [
        span_node(span)
        for span in join_spans([line for line in lines if line], LINE_SEPARATOR)
    ]
    return text_node(children)


def read_resource(params):
    state = params.get("_meta", {}).get(STATE_META_KEY, {})
    TASKLIST_REGISTRATION.publish(tasklist_path(state))
    tree = build_widget_tree(state, deadline_seconds=WIDGET_DEADLINE_SECONDS)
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
