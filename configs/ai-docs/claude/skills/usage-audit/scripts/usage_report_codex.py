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


def iter_token_counts(path):
    """(epoch, tokens) for each token_count event in a rollout
    file."""
    with open(path) as handle:
        for line in handle:
            record = json.loads(line)
            payload = record["payload"]
            if record["type"] != "event_msg" or payload["type"] != "token_count":
                continue
            if payload["info"] is None:
                continue
            tokens = payload["info"]["last_token_usage"]["total_tokens"]
            yield parse_ts(record["timestamp"]), tokens


def read_codex_usage(sessions_root, since_epoch, until_epoch):
    """Codex tokens per local day for events inside the window.

    {"sessions": N, "total_tokens": N,
     "by_day": {day: {"sessions": N, "total_tokens": N}}}
    """
    day_sessions = {}
    day_tokens = {}
    for path in iter_rollout_paths(sessions_root):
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
