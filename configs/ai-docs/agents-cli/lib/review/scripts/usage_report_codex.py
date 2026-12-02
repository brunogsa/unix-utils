# usage_report_codex - Codex token usage per local day, read
# from the rollout files under ~/.codex/sessions.
#
# Imported by claude-usage-report.py, which adds the result to
# its payload as "codex".
#
# Rollout layout, from openai/codex
# codex-rs/app-server/tests/common/rollout.rs
# (sessions/YYYY/MM/DD/rollout-<ts>-<id>.jsonl).
#
# Each line is one {timestamp, type, payload} JSON object.
# A token_count event's payload.info.last_token_usage holds
# the tokens of one response.
#

import json
import os

from usage_report_core import local_day, parse_ts


def iter_rollout_paths(sessions_root):
    """Every rollout .jsonl under the sessions root, sorted for
    stable output. A root that does not exist yields nothing."""
    for dirpath, _, names in os.walk(sessions_root):
        for name in sorted(names):
            if name.endswith(".jsonl"):
                yield os.path.join(dirpath, name)


class CodexLayoutError(Exception):
    """A rollout file is not in the layout this reader knows.
    The message names the file."""

    def __init__(self, path, reason):
        super().__init__(f"unknown Codex rollout layout in {path}: {reason}")


def parse_rollout_line(path, line):
    """One rollout line -> (epoch, record), or a
    CodexLayoutError naming the file."""
    try:
        record = json.loads(line)
    except json.JSONDecodeError as error:
        raise CodexLayoutError(path, f"line is not JSON ({error})")
    is_envelope = (
        isinstance(record, dict)
        and isinstance(record.get("type"), str)
        and isinstance(record.get("payload"), dict))
    epoch = parse_ts(record.get("timestamp")) if is_envelope else None
    if epoch is None:
        raise CodexLayoutError(
            path, "line is not a {timestamp, type, payload} object")
    return epoch, record


def token_count_tokens(path, payload):
    """The tokens of one token_count payload, or None when
    Codex has no usage yet (info is null)."""
    info = payload.get("info")
    if info is None:
        return None
    tokens = (info.get("last_token_usage") or {}).get("total_tokens")
    if not isinstance(tokens, int):
        raise CodexLayoutError(
            path, "token_count has no info.last_token_usage.total_tokens")
    return tokens


def iter_token_counts(path):
    """(epoch, tokens) for each token_count event in a rollout
    file."""
    with open(path) as handle:
        for line in handle:
            epoch, record = parse_rollout_line(path, line)
            payload = record["payload"]
            is_token_count = (
                record["type"] == "event_msg"
                and payload.get("type") == "token_count")
            if not is_token_count:
                continue
            tokens = token_count_tokens(path, payload)
            if tokens is not None:
                yield epoch, tokens


def read_codex_usage(*, sessions_root, since_epoch, until_epoch):
    """Codex tokens per local day for events inside the window.

    {"sessions": N, "total_tokens": N,
     "by_day": {day: {"sessions": N, "total_tokens": N}}}
    """
    day_sessions = {}
    day_tokens = {}
    for path in iter_rollout_paths(sessions_root):
        # A rollout last written before the window holds no
        # event inside it, so its layout never decides this
        # report.
        if os.path.getmtime(path) < since_epoch:
            continue
        for epoch, tokens in iter_token_counts(path):
            if not since_epoch <= epoch <= until_epoch:
                continue
            day = local_day(epoch)
            day_sessions.setdefault(day, set()).add(path)
            day_tokens[day] = day_tokens.get(day, 0) + tokens
    all_sessions = set().union(*day_sessions.values())
    return {
        "sessions": len(all_sessions),
        "total_tokens": sum(day_tokens.values()),
        "by_day": {
            day: {"sessions": len(day_sessions[day]),
                  "total_tokens": day_tokens[day]}
            for day in sorted(day_tokens)},
    }
