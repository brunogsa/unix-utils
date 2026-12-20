"""The session-cost and subagent-cost segments, priced from the
transcripts the statusline JSON points at.

Each scan runs under STATUSLINE_TRANSCRIPT_SCAN_TIMEOUT_SECS, so
a huge transcript degrades the figure instead of stalling the
row."""

import glob
import os
from dataclasses import dataclass
from typing import Optional

from . import proc, rates
from .pricing import Figures, UnreadableTranscript, price_transcripts
from .values import JqError, awk_number, raw_field

TRANSCRIPT_SCAN_TIMEOUT_VARIABLE = "STATUSLINE_TRANSCRIPT_SCAN_TIMEOUT_SECS"
NO_TRANSCRIPTS = 1
SCAN_FAILED = 2
JQ_RUNTIME_ERROR = 5


@dataclass
class Scan:
    """What one priced scan produced: the shell exit status it
    maps to, and its figures when it printed any."""

    status: int
    figures: Optional[Figures]


def _priced(transcript_paths, env, scripts_dir):
    """Price transcripts under the scan timeout, mapped onto the
    exit statuses the shell pipeline reported."""
    deadline = proc.Deadline(proc.timeout_secs(env, TRANSCRIPT_SCAN_TIMEOUT_VARIABLE))
    try:
        model_rates = rates.read_model_rates(env, scripts_dir, deadline)
        return Scan(0, price_transcripts(transcript_paths, model_rates, deadline))
    except rates.RatesUnavailable:
        return Scan(NO_TRANSCRIPTS, None)
    except UnreadableTranscript as unreadable:
        return Scan(SCAN_FAILED, unreadable.figures)
    except JqError:
        return Scan(JQ_RUNTIME_ERROR, None)
    except proc.TimedOut:
        return Scan(proc.TIMEOUT_EXIT, None)


def _shell_dirname(path):
    stripped = path.rstrip("/")
    if not stripped:
        return "/" if path else "."
    head = stripped.rpartition("/")[0].rstrip("/")
    if "/" not in stripped:
        return "."
    return head or "/"


def _shell_basename(path, suffix):
    stripped = path.rstrip("/") or path[:1]
    name = stripped.rpartition("/")[2]
    return name[: -len(suffix)] if name.endswith(suffix) and name != suffix else name


def subagent_transcript_dir(transcript_path):
    """Where Claude Code keeps the sub-agent transcripts of the
    session logged at transcript_path."""
    stem = _shell_basename(transcript_path, ".jsonl")
    return f"{_shell_dirname(transcript_path)}/{stem}/subagents"


def _subagent_scan(transcript_path, env, scripts_dir):
    directory = subagent_transcript_dir(transcript_path)
    if not os.path.isdir(directory):
        return Scan(NO_TRANSCRIPTS, None)
    transcripts = sorted(glob.glob(glob.escape(directory) + "/agent-*.jsonl"))
    if not transcripts:
        return Scan(NO_TRANSCRIPTS, None)
    scan = _priced(transcripts, env, scripts_dir)
    if scan.status in (0, proc.TIMEOUT_EXIT):
        return scan
    return Scan(SCAN_FAILED, None)


def _readable_transcript(payload):
    transcript_path = raw_field(payload, "transcript_path") or ""
    is_readable = bool(transcript_path) and os.access(transcript_path, os.R_OK)
    return transcript_path, is_readable


def session_cost(payload, env, scripts_dir):
    """"$12.34" for the main transcript, "~" prefixed when a
    turn had no known rate; the payload's own total when it
    cannot be priced."""
    transcript_path, is_readable = _readable_transcript(payload)
    figures = _priced([transcript_path], env, scripts_dir).figures if is_readable else None
    if figures is not None:
        floor_mark = "~" if figures.executor_unpriced > 0 else ""
        return "%s$%.2f\n" % (floor_mark, figures.executor_cost)
    total = raw_field(payload, "cost", "total_cost_usd")
    return "" if total is None else "$%.2f\n" % awk_number(total)


def _addendum(main, subagents, has_failed_scan):
    main = main or Figures(0.0, 0, 0.0, 0)
    subagents = subagents or Figures(0.0, 0, 0.0, 0)
    cost = "%.2f" % (main.advisor_cost + subagents.executor_cost + subagents.advisor_cost)
    unpriced = main.advisor_unpriced + subagents.executor_unpriced + subagents.advisor_unpriced
    is_floor = unpriced > 0 or has_failed_scan
    if cost == "0.00" and not is_floor:
        return ""
    return "+ %s$%s\n" % ("~" if is_floor else "", cost)


def subagent_cost(payload, env, scripts_dir):
    """"+ $12.34" for the sub-agents plus the main transcript's
    advisor consults; "~" marks a floor, "+ ?" a failed scan
    with nothing priced, and nothing at all when the sum is
    under a cent."""
    transcript_path, is_readable = _readable_transcript(payload)
    if not transcript_path:
        return ""
    main = _priced([transcript_path], env, scripts_dir) if is_readable else Scan(0, None)
    has_failed_scan = main.status != 0
    main_figures = main.figures if main.status == 0 else None
    subagents = _subagent_scan(transcript_path, env, scripts_dir)
    has_failed_scan = has_failed_scan or subagents.status not in (0, NO_TRANSCRIPTS)
    subagent_figures = subagents.figures if subagents.status == 0 else None
    if main_figures is None and subagent_figures is None:
        return "+ ?\n" if has_failed_scan else ""
    return _addendum(main_figures, subagent_figures, has_failed_scan)
