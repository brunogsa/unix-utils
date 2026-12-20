"""Command-line entry for statusline-tier: one segment per run.

ccstatusline's Custom Command widget runs each segment with
execSync(), which throws on a non-zero exit and renders a
visible "[Exit: N]" token. So an unavailable segment exits 0
with empty stdout, the widget's omission path."""

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Callable, Mapping

from . import cost, duration, rows, spend, tier
from .usage import HELP_TEXT

HELP_FLAGS = ("-h", "--help")
ADVISOR_POLICY_SCRIPT = "advisor_policy.py"


@dataclass
class Invocation:
    """What one run reads and writes: its environment, a stdin
    reader, its binary output streams, a wall clock in epoch
    seconds and the directory holding the helper scripts it
    runs."""

    env: Mapping[str, str]
    read_stdin: Callable[[], bytes]
    out: BinaryIO
    err: BinaryIO
    now: Callable[[], float]
    scripts_dir: Path


def _write(stream, text):
    stream.write(text.encode("utf-8", "surrogateescape"))


def _payload(invocation):
    return invocation.read_stdin().decode("utf-8", "replace")


def _capitalized(line):
    first = line[:1]
    return (first.upper() if "a" <= first <= "z" else first) + line[1:]


def run_tier(invocation):
    resolved = tier.resolve_tier(invocation.env)
    if resolved is not None:
        lines = resolved.split("\n")
        _write(invocation.out, "".join(_capitalized(line) + "\n" for line in lines))
    return 0


def run_advisor(invocation):
    argv = ["python3", str(invocation.scripts_dir / ADVISOR_POLICY_SCRIPT)]
    try:
        policy = subprocess.run(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=dict(invocation.env), check=False,
        )
    except OSError:
        _write(invocation.out, "off\n")
        return 0
    invocation.out.write(policy.stdout)
    if policy.returncode != 0:
        _write(invocation.out, "off\n")
    return 0


def run_duration(invocation):
    payload = _payload(invocation)
    try:
        segment = duration.session_duration(payload, int(invocation.now()))
    except duration.NotAnInteger as error:
        _write(invocation.err, f"statusline-tier: total_duration_ms is not an integer: {error}\n")
        return 1
    _write(invocation.out, segment)
    return 0


def run_spend_limit(invocation):
    _write(invocation.out, spend.monthly_spend_limit(invocation.env))
    return 0


def run_session_cost(invocation):
    payload = _payload(invocation)
    _write(invocation.out, cost.session_cost(payload, invocation.env, invocation.scripts_dir))
    return 0


def run_subagent_cost(invocation):
    payload = _payload(invocation)
    _write(invocation.out, cost.subagent_cost(payload, invocation.env, invocation.scripts_dir))
    return 0


def run_filter(invocation):
    resolved = tier.resolve_tier(invocation.env) or ""
    is_absent = rows.is_five_hour_limit_absent(invocation.env.get("STATUSLINE_PAYLOAD", ""))
    invocation.out.write(rows.filter_rows(invocation.read_stdin(), resolved, is_absent))
    return 0


MODES = {
    "tier": run_tier,
    "advisor": run_advisor,
    "duration": run_duration,
    "spend-limit": run_spend_limit,
    "session-cost": run_session_cost,
    "subagent-cost": run_subagent_cost,
    "filter": run_filter,
}


def main(arguments, invocation):
    mode = arguments[0] if arguments else ""
    if mode in HELP_FLAGS:
        _write(invocation.out, HELP_TEXT)
        return 0
    if mode not in MODES:
        _write(invocation.err, HELP_TEXT)
        return 1
    return MODES[mode](invocation)
