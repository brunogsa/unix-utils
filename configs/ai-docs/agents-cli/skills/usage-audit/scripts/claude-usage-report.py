#!/usr/bin/env python3
# claude-usage-report - Estimate Claude Code token spend from
# local transcripts.
#
# Usage:
#   claude-usage-report.py --backfill
#     Write a snapshot per missing closed day.
#
#   claude-usage-report.py --backfill --rebuild
#     Also redo days already snapshotted.
#
#   claude-usage-report.py --day YYYY-MM-DD
#     One calendar day.
#
#   claude-usage-report.py [--days N] [--top N]
#     Ad-hoc rolling window (never snapshots), with Codex
#     token totals read from ~/.codex/sessions.
#
#   claude-usage-report.py --json
#     Machine-readable aggregates.
#
#   claude-usage-report.py --session SID --json
#     One session id (never snapshots).
#
#   claude-usage-report.py --review-measures
#       [--change-date YYYY-MM-DD]
#     Run the review-measure capture, then print the review
#     measures report from its stores (never snapshots).
#
# Reads every transcript under ~/.claude/projects and prices
# each API response at Anthropic LIST prices (MODEL_PRICES
# in usage_report_core.py).
#
# Answers: where did the spend go - main loop vs subagents,
# model family, day, subagent type, skill (both whole-session
# and marginal/non-overlapping), and the costliest sessions.
#
# "Response", not "record": one API response is written as one
# transcript record PER CONTENT BLOCK, each stamped with the
# same message.usage, so summing records bills a response once
# per block it emitted.
#
# See billing_id() - this went unnoticed long enough to inflate
# every snapshot written before 2026-07-27.
#
# Every snapshot now carries a ccusage token cross-check so it
# cannot recur silently; see the reconcile_tokens() block for
# why tokens and not dollars.
#
# The committed record is one snapshot per CLOSED LOCAL CALENDAR
# DAY.
#
# That unit is what makes the history comparable, and each
# property below was a live bug in the previous rolling-window
# design:
#
# - Immutable: a day's aggregate never changes once the day is
#   over, so a backfilled day equals a day captured live.
#   Windows captured mid-day did not - 2026-07-24 read $49 when
#   sampled at 21:49 that day vs $413 once closed.
#
# - Non-overlapping: window snapshots double-counted. The 7-day
#   2026-07-25 snapshot fully contained both the 2026-07-19 and
#   2026-07-23 snapshots, so every "before -> after" delta
#   between them compared a set to its superset.
#
# - Self-dividing: cost_per_day is just the day's total, so the
#   old divisor bug (total / nominal window_days, while cost
#   spanned window_days + 1 buckets) cannot recur. It had
#   inflated the 2026-07-19 snapshot 2x.
#
# - LOCAL, not UTC: bucketing on the raw UTC timestamp prefix
#   misfiled 44.2% of priced records (12,693 sampled) for a
#   UTC-3 user who works evenings.
#
# The code is split across this entry point and three sibling
# modules in the same directory:
#
# - usage_report_core: pricing, repo class, record primitives.
# - usage_report_scan: one transcript -> stats, subagent links.
# - usage_report_aggregate: the window rollup and its payload.
#
# This script re-exports their public names, so tests and
# other scripts keep loading everything from here.

import argparse
import glob
import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from datetime import date, datetime, timedelta

# realpath resolves the ~/.claude symlink, and a caller that
# loads this file by path (tests, extract-session-timeline.py)
# never has this directory on sys.path, so add it before the
# sibling imports below.
SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from usage_report_core import (
    FAST_MODE_PRICES, INTERRUPT_SENTINEL, MODEL_PRICES,
    SONNET_5_INTRO_LAST_DAY, SONNET_5_INTRO_PRICES, TOKEN_KINDS,
    is_human_message, iter_records, local_day, message_rates,
    parse_ts)
from usage_report_scan import (
    attribute_subagent, collect_agent_spawns, match_spawn)
from usage_report_codex import CodexLayoutError, read_codex_usage
from usage_report_codex_daily import codex_days
from usage_report_aggregate import (
    aggregate, build_payload, derived_metrics)

# Names this file never reads itself but re-exports: the tests
# and audit-session's extract-session-timeline.py load this
# file by path and read them off the loaded module.
__all__ = [
    "FAST_MODE_PRICES", "INTERRUPT_SENTINEL", "MODEL_PRICES",
    "SONNET_5_INTRO_LAST_DAY", "SONNET_5_INTRO_PRICES",
    "attribute_subagent", "collect_agent_spawns",
    "is_human_message", "iter_records", "match_spawn",
    "message_rates", "parse_ts",
]

TRANSCRIPTS_ROOT = os.path.expanduser("~/.claude/projects")

# Codex writes one rollout .jsonl per session under
# YYYY/MM/DD/ folders here.
CODEX_SESSIONS_ROOT = os.path.join(
    os.path.abspath(os.path.expanduser(os.environ.get("CODEX_HOME") or "~/.codex")),
    "sessions")

# The skills and agents folders whose frontmatter declares the
# review caps.
CLAUDE_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, "..", "..", ".."))
REVIEW_CAPS_ROOTS = [
    os.path.join(CLAUDE_DIR, "skills"), os.path.join(CLAUDE_DIR, "agents")]

# realpath resolves the ~/.claude symlink so snapshots land in
# the repo checkout.
HISTORY_DIR = os.path.normpath(
    os.path.join(SCRIPT_DIR, "..", "usage-history"))


def day_bounds(day):
    """A 'YYYY-MM-DD' local day -> (start_epoch inclusive,
    end_epoch exclusive)."""
    start = datetime.strptime(day, "%Y-%m-%d")
    return start.timestamp(), (start + timedelta(days=1)).timestamp()


def iter_transcript_paths():
    """Every .jsonl file under TRANSCRIPTS_ROOT, main and
    subagent alike."""
    for dirpath, _, names in os.walk(TRANSCRIPTS_ROOT):
        for name in names:
            if name.endswith(".jsonl"):
                yield os.path.join(dirpath, name)


def find_transcripts(since_epoch):
    """All .jsonl transcripts that COULD hold records at/after
    since_epoch.

    mtime is a file's LAST write, so a file older than
    since_epoch cannot hold a record after it - a sound lower
    bound. There is deliberately no upper bound: a file
    written today may still carry records from weeks ago
    (resumed or long-running sessions), so the window's far
    end is enforced per record in scan_transcript() instead.
    Skipping recent files here would silently drop exactly the
    old records a backfill exists to recover.
    """
    main_files, subagent_files = [], []
    for path in iter_transcript_paths():
        try:
            modified = os.path.getmtime(path)
        except OSError:
            continue
        if modified < since_epoch:
            continue
        if "/subagents/" in path:
            subagent_files.append(path)
        else:
            main_files.append(path)
    return main_files, subagent_files


def project_directories():
    """Every ~/.claude/projects/*/ directory, sorted for stable
    --session error output."""
    return sorted(entry.path for entry in os.scandir(TRANSCRIPTS_ROOT) if entry.is_dir())


def find_session_transcripts(sid):
    """(main_path, subagent_paths) for one session id, searched
    across every project directory rather than only the
    caller's cwd project - a --session audit commonly targets
    a past run made from a different working directory than
    the one auditing it now. main_path is None when no project
    directory holds "<sid>.jsonl"; subagent_paths is [] in
    that case.
    """
    for project_dir in project_directories():
        main_path = os.path.join(project_dir, f"{sid}.jsonl")
        if os.path.isfile(main_path):
            subagent_glob = os.path.join(project_dir, sid, "subagents", "*.jsonl")
            return main_path, sorted(glob.glob(subagent_glob))
    return None, []


def exit_session_not_found(sid):
    """Exit 1 naming every project directory searched - the one
    failure path for a sid that matches no transcript. Shared
    with extract-session-timeline.py, which imports this
    module rather than re-deriving the message: two copies
    would let the two entry points drift into reporting the
    same failure differently."""
    print(f"session {sid!r} not found. Searched project directories:", file=sys.stderr)
    for project_dir in project_directories():
        print(f"  {project_dir}", file=sys.stderr)
    sys.exit(1)


def oldest_retained_day():
    """Local day of the oldest transcript still on disk, or None
    when there are none.

    Claude Code prunes transcripts on `cleanupPeriodDays`
    (default 30), so days before this are unmeasurable rather
    than idle - the difference a $0 snapshot would otherwise
    erase. Feeds the `coverage` field in build_payload().
    """
    oldest = None
    for dirpath, _, names in os.walk(TRANSCRIPTS_ROOT):
        for name in names:
            if not name.endswith(".jsonl"):
                continue
            try:
                mtime = os.path.getmtime(os.path.join(dirpath, name))
            except OSError:
                continue
            if oldest is None or mtime < oldest:
                oldest = mtime
    return local_day(oldest) if oldest is not None else None


def day_coverage(day, retention_floor):
    """How much of `day` the transcripts on disk can still
    account for.

    The floor day is "partial", never "complete": the prune
    cuts through it at an hour, not at midnight, so its
    earlier sessions are already gone while the ones that ran
    past the cut survive. Calling it complete is what let
    2026-07-09 be measured at 68% of its real spend and read
    as a counting bug.
    """
    if not retention_floor or day < retention_floor:
        return "unretained"
    return "partial" if day == retention_floor else "complete"


def render_text(result, top_n):
    grand = result["main_cost"] + result["subagent_cost"]
    if grand == 0:
        print("No priced messages found in the window.")
        return
    derived = derived_metrics(result)
    main_pct = result["main_cost"] / grand * 100
    print(f"TOTAL (list prices): ${grand:.2f}  "
          f"main=${result['main_cost']:.2f} ({main_pct:.0f}%)  "
          f"sub=${result['subagent_cost']:.2f} ({100 - main_pct:.0f}%)")
    render_health_and_tokens(result, derived)
    render_cost_tables(result)
    render_subagent_types(result)
    render_skill_tables(result)
    render_ab_tests(result)
    render_top_sessions(result, top_n)


def render_health_and_tokens(result, derived):
    print("\n== SESSION HEALTH (main sessions) ==")
    print(f"sessions={derived['session_count']}  wall-clock={derived['session_hours']:.1f}h  "
          f"api_calls={derived['api_calls']} (main={result['api_calls']['main']}, sub={result['api_calls']['sub']})")
    print(f"compactions={result['compactions']}  user_messages={result['user_messages']}  "
          f"interruptions={result['interruptions']}  "
          f"cost/user_message=${derived['cost_per_user_message']:.2f}")

    tokens = result["tokens"]
    print("\n== TOKENS (window totals) ==")
    for kind in TOKEN_KINDS:
        print(f"{kind}\t{tokens[kind]:,}")
    print(f"cache hit rate: {derived['cache_hit_rate']:.1%}  "
          f"thinking blocks: {result['thinking_blocks']:,} "
          f"({derived['thinking_block_share']:.1%} of assistant blocks; "
          f"thinking tokens hide inside output_tokens)")


def render_cost_tables(result):
    print("\n== BY MODEL FAMILY ==")
    for family, cost in sorted(result["by_family"].items(), key=lambda kv: -kv[1]):
        print(f"{family}\t${cost:.2f}")

    # Exact model, not just family: Sonnet 5 bills under its
    # family during its intro window and fast-mode Opus bills
    # double, so the family row alone can no longer be
    # reconciled against a bill or against ccusage.
    print("\n== BY MODEL ==")
    for model, cost in sorted(result["by_model"].items(), key=lambda kv: -kv[1]):
        print(f"{model}\t${cost:.2f}")

    print("\n== BY DAY (main / sub) ==")
    for day in sorted(result["by_day"]):
        split = result["by_day"][day]
        print(f"{day}\tmain=${split['main']:.0f}\tsub=${split['sub']:.0f}"
              f"\ttotal=${split['main'] + split['sub']:.0f}")


def render_subagent_types(result):
    print("\n== BY SUBAGENT TYPE ==")
    ranked_types = sorted(result["by_subagent_type"].items(), key=lambda kv: -kv[1]["cost"])
    for spawn_type, stats in ranked_types:
        avg = stats["cost"] / max(stats["runs"], 1)
        print(f"{spawn_type}\t${stats['cost']:.2f}\tn={stats['runs']}\tavg=${avg:.2f}")


def render_skill_tables(result):
    print("\n== BY SKILL (session own+sub cost/tokens; rows overlap - a session "
          "counts under every skill it invoked, so avg inherits whole-session cost) ==")
    ranked_skills = sorted(result["by_skill"].items(), key=lambda kv: -kv[1]["cost"])
    for skill, stats in ranked_skills:
        avg = stats["cost"] / max(stats["invocations"], 1)
        total_tokens = sum(stats["tokens"].values())
        print(f"{skill}\t${stats['cost']:.2f}\tn={stats['invocations']}\tavg=${avg:.2f}\t"
              f"tokens={total_tokens:,}\tsessions={stats['sessions']}\t"
              f"compactions={stats['compactions']}\tinterruptions={stats['interruptions']}")

    print("\n== BY SKILL (MARGINAL: non-overlapping, sums toward the total) ==")
    print("caveat: dedicated_cost is exact (session had only this skill); "
          "mixed_cost_est is a span-based approximation, not exact.")
    ranked_marginal = sorted(
        result["by_skill_marginal"].items(),
        key=lambda kv: -(kv[1]["dedicated_cost"] + kv[1]["mixed_cost_estimate"]))
    for skill, stats in ranked_marginal:
        total = stats["dedicated_cost"] + stats["mixed_cost_estimate"]
        print(f"{skill}\ttotal=${total:.2f}\t"
              f"dedicated=${stats['dedicated_cost']:.2f} (n={stats['dedicated_sessions']})\t"
              f"mixed_est=${stats['mixed_cost_estimate']:.2f} (n={stats['mixed_sessions']})")


def render_ab_tests(result):
    if result["ab_tests"] or result["ab_contaminated"]:
        print("\n== AB TESTS ([ABTest] markers found in chat transcripts) ==")
        experiments = sorted(set(result["ab_tests"]) | set(result["ab_contaminated"]))
        for experiment in experiments:
            print(f"{experiment}:")
            arms = result["ab_tests"].get(experiment, {})
            for arm, stats in sorted(arms.items()):
                total_tokens = sum(stats["tokens"].values())
                avg = stats["cost"] / max(stats["trials"], 1)
                print(f"\tarm={arm}\ttrials={stats['trials']}\tsessions={stats['sessions']}\t"
                      f"cost=${stats['cost']:.2f}\tavg=${avg:.2f}/trial\t"
                      f"tokens={total_tokens:,}\toverrides={stats['overrides']}")
            contaminated = result["ab_contaminated"].get(experiment, 0)
            if contaminated:
                print(f"\tcontaminated_sessions={contaminated} "
                      f"(session carried 2+ arms; cost excluded from every arm)")


def render_top_sessions(result, top_n):
    print(f"\n== TOP {top_n} MAIN SESSIONS (own cost, + their subagents) ==")
    ranked_sessions = sorted(result["sessions"], key=lambda s: -s["cost"])[:top_n]
    for session in ranked_sessions:
        subs = result["subagents_per_session"].get(session["path"], {"cost": 0.0, "runs": 0})
        short_name = session["path"].replace(TRANSCRIPTS_ROOT + "/", "")
        title = session["title"] or "(no ai-title recorded)"
        total_tokens = sum(session["tokens"].values())
        print(f"${session['cost']:.2f}\t(+${subs['cost']:.2f} sub, n={subs['runs']})\t"
              f"{session['duration_s'] / 3600:.1f}h\tcompactions={session['compactions']}\t"
              f"user_msgs={session['user_messages']}\t{title}")
        print(f"\ttokens={total_tokens:,} (out={session['tokens']['output']:,})\t"
              f"cache_hit={session['cache_hit_rate']:.1%}\t{short_name}")


SNAPSHOTS_DIR = os.path.join(HISTORY_DIR, "snapshots")
SNAPSHOT_DAY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")


def write_snapshot(payload, day):
    """Persist one closed day's aggregate, named for the day it
    MEASURES.

    The old naming used the run date, so a file said when it
    was captured rather than what it covered - and a same-day
    rerun at a different --days silently replaced a different
    period under an identical name. Keying on the measured day
    makes a rewrite idempotent instead of destructive.
    """
    os.makedirs(SNAPSHOTS_DIR, exist_ok=True)
    path = os.path.join(SNAPSHOTS_DIR, f"{day}.json")
    with tempfile.NamedTemporaryFile(mode="w", dir=SNAPSHOTS_DIR, delete=False) as fh:
        temporary_path = fh.name
        try:
            json.dump(payload, fh, indent=2)
            fh.write("\n")
            fh.close()
            os.replace(temporary_path, path)
        finally:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)
    return path


def keep_richer_snapshot(payload, day, coverage):
    """The existing snapshot's path when it outvalues
    `payload`, else None.

    A rewrite is idempotent only while the day's transcripts
    are still on disk. Once the prune reaches them the same
    code path becomes the most destructive operation here:
    `--rebuild` is mandatory after any aggregation fix, and it
    would replace a day measured while its records existed
    with a $0 reading of their absence. Measured on
    2026-08-09: rebuilding 2026-06-14 writes $0.00 over a
    committed $5.62, and 2026-07-10 drops $507.89 to $507.54.

    Gated on coverage so a genuine correction still lands. The
    2026-07-27 dedup fix cut 2026-07-20 from $441.44 to
    $130.16 - a fully retained day measured lower is the fix
    working, not history being lost.
    """
    if coverage == "complete":
        return None
    path = os.path.join(SNAPSHOTS_DIR, f"{day}.json")
    try:
        with open(path) as fh:
            existing = json.load(fh)
    except (OSError, ValueError):
        return None
    return path if existing.get("total", 0.0) > payload["total"] else None


def existing_snapshot_days():
    """Local days already committed under snapshots/."""
    try:
        names = os.listdir(SNAPSHOTS_DIR)
    except OSError:
        return set()
    return {m.group(1) for m in (SNAPSHOT_DAY_RE.match(n) for n in names) if m}


def day_range(first_day, last_day):
    """Every local day from first_day to last_day inclusive,
    ascending."""
    start = datetime.strptime(first_day, "%Y-%m-%d").date()
    end = datetime.strptime(last_day, "%Y-%m-%d").date()
    return [(start + timedelta(days=offset)).isoformat()
            for offset in range((end - start).days + 1)]


# --- ccusage cross-check --------------------------------------
# ccusage (github.com/ryoppippi/ccusage) reads the same
# transcripts and is the nearest thing to an independent second
# opinion on this script.
#
# It is wired in as a TOKEN oracle only, and that restriction is
# the whole design:
#
# - Its token counts are exact.
#
#   On 2026-07-20 its input, output and cache-read totals
#   matched this script to the single token once the billing-key
#   dedup landed.
#
#   That makes it a live regression test for the one bug that
#   had inflated this entire history ~3x, and for any future
#   transcript-shape change that reintroduces it.
#
# - Its DOLLARS cannot be trusted.
#
#   It prices from a LiteLLM snapshot bundled into the npm
#   package, and on 2026-07-27 that snapshot was missing 4 of
#   the 5 models in this workload.
#
#   An unknown model costs $0 with no warning, so `ccusage
#   --offline` priced that same ~$130 day at $0.92.
#
#   With network it fetches fresher prices but is not
#   reproducible: $148.67 and $122.34 for the same closed day,
#   one hour apart.
#
#   Backed out of its own per-model totals, its implied input
#   rates were $7.67/MTok for Opus 4.8 and $13.41/MTok for Fable
#   5, against Anthropic's published $5 and $10.
#
# So dollars stay computed here from the dated Anthropic table
# in usage_report_core.py, and ccusage answers only the
# question it answers reliably: did you count the same tokens.
#
# That is also what retires the old manual "re-verify PRICES
# before quoting dollars" step - the check that actually catches
# regressions now runs on every snapshot instead of on whoever
# remembers.
CCUSAGE_TOKEN_TOLERANCE = 0.005

# day -> ccusage token totals.
# Primed once per run over the whole backfill range because
# ccusage rescans every transcript on each invocation; 42
# single-day calls cost 42 full scans.
_ccusage_days = {}


def prime_ccusage(first_day, last_day):
    """Load ccusage's per-day totals for a range. False when it
    cannot run."""
    if shutil.which("ccusage") is None:
        return False
    try:
        out = subprocess.run(
            ["ccusage", "daily", "--json",
             "--since", first_day.replace("-", ""),
             "--until", last_day.replace("-", "")],
            capture_output=True, text=True, check=True, timeout=900)
        entries = json.loads(out.stdout)["daily"]

        # Staged in a local dict so a mid-loop schema failure
        # leaves the shared cache untouched rather than
        # half-filled with an unusable range.
        parsed = {}
        for entry in entries:
            # ccusage 20.x renamed this key `date` ->
            # `period` and added an `agent`
            # dimension whose non-"all" rows break the same day
            # down per agent.
            #
            # Reading those on top of "all" would double-count
            # the day, so keep only the aggregate row.
            if entry.get("agent", "all") != "all":
                continue
            parsed[entry.get("period") or entry["date"]] = {
                "input": entry.get("inputTokens", 0) or 0,
                "output": entry.get("outputTokens", 0) or 0,
                "cache_read": entry.get("cacheReadTokens", 0) or 0,
                "cache_write": entry.get("cacheCreationTokens", 0) or 0,
                "cost": entry.get("totalCost", 0.0) or 0.0,
            }

    # The entry loop sits inside the try because this is an
    # advisory cross-check: the next schema rename must
    # degrade the affected days to `reconciliation:
    # "unavailable"`.
    #
    # It never aborts the measurement it only verifies.
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as err:
        print(f"ccusage cross-check unavailable: {err}", file=sys.stderr)
        return False
    _ccusage_days.update(parsed)

    # A day ccusage omits is a real zero, not a failed lookup -
    # record it as one so an idle day reconciles "ok" instead of
    # "unavailable".
    empty = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cost": 0.0}
    for day in day_range(first_day, last_day):
        _ccusage_days.setdefault(day, dict(empty))
    return True


def reconcile_tokens(result, day):
    """This run's token totals for `day` against ccusage's,
    bucket by bucket."""
    mine = {
        "input": result["tokens"]["input"],
        "output": result["tokens"]["output"],
        "cache_read": result["tokens"]["cache_read"],

        # ccusage reports one flat cache-creation figure; this
        # script splits it by TTL because the two bill at
        # different multiples.
        # Sum to compare.
        "cache_write": result["tokens"]["cache_write_5m"] + result["tokens"]["cache_write_1h"],
    }
    if day not in _ccusage_days and not prime_ccusage(day, day):
        return {"status": "unavailable", "script_tokens": mine}
    reference = _ccusage_days[day]
    buckets = {}
    worst = 0.0
    for kind, count in mine.items():
        other = reference[kind]
        scale = max(count, other)
        drift = 0.0 if not scale else (count - other) / scale
        worst = max(worst, abs(drift))
        buckets[kind] = {"script": count, "ccusage": other,
                         "delta_pct": round(drift * 100, 3)}
    return {
        "status": "ok" if worst <= CCUSAGE_TOKEN_TOLERANCE else "drift",
        "worst_delta_pct": round(worst * 100, 3),
        "tokens": buckets,

        # Recorded for visibility, never compared against: see
        # the note above.
        "ccusage_cost_untrusted": round(reference["cost"], 2),
    }


def snapshot_day(day, top_n, *, codex=None, claude_files=None):
    """Aggregate one closed local day and commit it.

    Returns (path, total cost, ccusage reconciliation status).

    The retention floor is read HERE, per day, rather than once
    per run. Claude Code prunes transcripts on its own
    schedule, so a multi-minute rebuild can straddle a prune
    and label every day it scans afterwards from a floor that
    stopped being true partway through.
    """
    since_epoch, until_epoch = day_bounds(day)
    main_files, subagent_files = (find_transcripts(since_epoch)
                                  if claude_files is None else claude_files)
    result = aggregate(main_files, subagent_files, since_epoch, until_epoch)
    coverage = day_coverage(day, oldest_retained_day())

    # A day the prune has reached can only measure LOWER
    # than it truly was, so its ccusage cross-check compares
    # two different corpora and reports the deleted spend as
    # a counting disagreement.
    #
    # Measured on 2026-07-09: the script read 342,450 input
    # tokens against a ccusage figure of 450,102 primed
    # minutes earlier, and re-running ccusage after the
    # prune returned 342,452.
    #
    # Nothing miscounted; the transcripts went away mid-run.
    if coverage == "complete":
        reconciliation = reconcile_tokens(result, day)
    else:
        reconciliation = {"status": coverage,
                          "script_tokens": {
                              "input": result["tokens"]["input"],
                              "output": result["tokens"]["output"],
                              "cache_read": result["tokens"]["cache_read"],
                              "cache_write": result["tokens"]["cache_write_5m"]
                              + result["tokens"]["cache_write_1h"]}}
    payload = build_payload(result, top_n, day=day, coverage=coverage,
                            reconciliation=reconciliation)
    kept = keep_richer_snapshot(payload, day, coverage)
    if kept is not None:
        with open(kept) as fh:
            payload = json.load(fh)
    if codex is not None:
        payload = with_codex_snapshot(payload, day, codex)
    if kept is not None and codex is None:
        return kept, payload["total"], "preserved"
    status = "preserved" if kept is not None else reconciliation["status"]
    return write_snapshot(payload, day), payload["total"], status


def with_codex_snapshot(payload, day, codex):
    path = os.path.join(SNAPSHOTS_DIR, f"{day}.json")
    try:
        with open(path) as fh:
            previous = json.load(fh).get("codex")
    except (OSError, ValueError):
        previous = None
    if previous:
        old_tokens = previous["tokens"].get("total_tokens", 0)
        new_tokens = codex["tokens"].get("total_tokens", 0)
        lost_usage = new_tokens < old_tokens
        lost_skill_export = (previous["skill_coverage"] == "complete"
                             and codex["skill_coverage"] != "complete")
        lost_messages = (previous["message_coverage"] == "complete"
                         and codex["message_coverage"] != "complete")
        if lost_usage or (previous["coverage"] == "complete"
                          and codex["coverage"] != "complete"):
            return dict(payload, codex=previous)
        if lost_skill_export:
            fields = ("skill_coverage", "by_skill", "by_skill_marginal")
            codex = dict(codex, **{key: previous[key] for key in fields})
            old_sessions = {row["id"]: row["skills"] for row in previous["top_sessions"]}
            codex["top_sessions"] = [
                dict(row, skills=old_sessions.get(row["id"], row["skills"]))
                for row in codex["top_sessions"]]
        if lost_messages:
            return dict(payload, codex=previous)
    return dict(payload, codex=codex)


def read_codex_days(days, args):
    bounds = {day: day_bounds(day) for day in days}
    snapshots, warnings = codex_days(
        sessions_root=CODEX_SESSIONS_ROOT, bounds=bounds, top_n=args.top,
        skills_path=getattr(args, "codex_skills", None))
    for warning in warnings:
        print(warning, file=sys.stderr)
    return snapshots


def claude_files_by_day(days):
    """Index transcript dates once per backfill."""
    since_epoch, _ = day_bounds(days[0])
    _, until_epoch = day_bounds(days[-1])
    main_files, subagent_files = find_transcripts(since_epoch)
    indexed_main = defaultdict(set)
    indexed_children = defaultdict(list)
    requested = set(days)
    for path in main_files + subagent_files:
        present = set()
        for record in iter_records(path):
            epoch = parse_ts(record.get("timestamp"))
            if epoch is not None and since_epoch <= epoch < until_epoch:
                present.add(local_day(epoch))
        for day in present & requested:
            if "/subagents/" in path:
                indexed_children[day].append(path)
                parent_dir = path.split("/subagents/", 1)[0]
                indexed_main[day].add(parent_dir + ".jsonl")
            else:
                indexed_main[day].add(path)
    return {day: ([path for path in main_files if path in indexed_main[day]],
                  indexed_children[day]) for day in days}


def run_backfill(args, last_closed_day):
    """Write a snapshot for every closed day in range that has
    none yet.

    Each day runs the SAME single-day path a live capture uses,
    rather than one pass bucketed across days. A 30-day rebuild
    costs a couple of minutes that way, but a backfilled day
    and a live-captured day come out byte-identical by
    construction - a second code path could drift from the
    first and silently split the history into two incomparable
    halves.
    """
    retention_floor = oldest_retained_day()
    first_day = args.since or retention_floor or last_closed_day
    last_day = min(args.until or last_closed_day, last_closed_day)
    if first_day > last_day:
        print(f"nothing to backfill: {first_day} is after the last closed day {last_day}.")
        return
    committed = existing_snapshot_days()

    # --rebuild re-measures days that already have a snapshot.
    # Normally skipping them is right - a closed day is
    # immutable, so recomputing it is wasted work.
    #
    # But when the AGGREGATION changes, every existing file is
    # wrong and skipping them is exactly the failure.
    #
    # The 2026-07-27 dedup fix left 42 committed days overstated
    # ~3x with no supported way to correct them short of
    # deleting the series by hand.
    missing = [d for d in day_range(first_day, last_day)
               if args.rebuild or d not in committed]
    if not missing:
        print(f"up to date: every day {first_day}..{last_day} already has a snapshot.")
        return
    verb = "rebuilding" if args.rebuild else "backfilling"
    print(f"{verb} {len(missing)} day(s) in {first_day}..{last_day} "
          f"(transcripts retained from {retention_floor or 'unknown'})")

    # One ccusage call for the whole range: it rescans every
    # transcript per invocation, so priming per day would
    # multiply the backfill's cost by the number of days.
    #
    # A failure here is non-fatal - each day then records
    # "unavailable" and the snapshot is still written.
    if os.path.isdir(TRANSCRIPTS_ROOT):
        prime_ccusage(first_day, last_day)
    codex = read_codex_days(missing, args)
    claude_files = claude_files_by_day(missing) if len(missing) > 1 else {}
    drifted, preserved = [], []
    for day in missing:
        path, total, status = snapshot_day(day, args.top, codex=codex[day],
                                           claude_files=claude_files.get(day))
        print(f"  {day}  Claude ${total:>9,.2f}  ccusage:{status:<12} "
              f"Codex {codex[day]['coverage']}  {os.path.basename(path)}")
        if status == "drift":
            drifted.append(day)
        elif status == "preserved":
            preserved.append(day)

    # Named individually rather than counted: a preserved
    # day is one this run could no longer measure, so the
    # reader needs which days now rest on an older run.
    if preserved:
        print(f"\nKEPT the committed snapshot on {len(preserved)} day(s): "
              f"{', '.join(preserved)}\n"
              f"  Their transcripts have been pruned, so re-measuring would "
              f"only have lowered a figure taken while the records existed.")

    # Surfaced at the end because a per-day line scrolls past on
    # a 40-day run, and a token disagreement means the
    # aggregation itself is wrong - the one failure mode that
    # silently poisons every comparison built on these files.
    if drifted:
        print(f"\nTOKEN DRIFT vs ccusage on {len(drifted)} day(s): {', '.join(drifted)}\n"
              f"  Counting disagrees with an independent reader. Treat these days' "
              f"figures as unverified until the cause is found.", file=sys.stderr)


def load_capture_module():
    """The capture runner, loaded by its dashed file path."""
    spec = importlib.util.spec_from_file_location(
        "capture_review_measures",
        os.path.join(SCRIPT_DIR, "capture-review-measures.py"))
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load capture runner in {SCRIPT_DIR}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_review_measures(change_date, capture_module):
    """Run the capture, then print the report from its stores.

    A capture that could not read a source still gets its
    report; the capture's exit code is returned for the caller.
    """
    report = importlib.import_module("review_measures_report")
    stores = capture_module.default_stores()
    exit_code = capture_module.main([], stores=stores)
    inputs = report.read_stores(stores, REVIEW_CAPS_ROOTS)
    change_day = None if change_date is None else change_date.isoformat()
    print(report.render_report(
        inputs.records, inputs.caps, inputs.pointers, change_day,
        inputs.gaps), end="")
    return exit_code


def main():
    parser = argparse.ArgumentParser(
        description="Estimate Claude Code token spend from ~/.claude/projects transcripts "
                    "(list prices; shares matter more than absolute dollars).")
    parser.add_argument("--backfill", action="store_true",
                        help="write a snapshot for every closed day that lacks one (default audit step)")
    parser.add_argument("--day", help="aggregate one local calendar day (YYYY-MM-DD) and snapshot it")
    parser.add_argument("--rebuild", action="store_true",
                        help="with --backfill, also re-measure days that already have a "
                             "snapshot (use after an aggregation or pricing fix)")
    parser.add_argument("--since", help="earliest day to backfill (default: oldest retained transcript)")
    parser.add_argument("--until", help="latest day to backfill (default: yesterday)")
    parser.add_argument("--days", type=int, default=7,
                        help="ad-hoc rolling-window report, in days (default: 7); never snapshots")
    parser.add_argument("--top", type=int, default=8, help="how many top sessions to show (default: 8)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable aggregates")
    parser.add_argument("--codex-skills", default=os.environ.get("USAGE_AUDIT_CODEX_SKILLS"),
                        help="local coverage manifest for exported Codex skill events")
    parser.add_argument("--session", metavar="SID",
                        help="aggregate one session id (its main transcript plus its "
                             "subagent runs), found under any ~/.claude/projects/*/ "
                             "directory; always emits JSON; never snapshots")
    parser.add_argument("--review-measures", action="store_true",
                        help="run the review-measure capture, then print the "
                             "review-measures report; never snapshots")
    parser.add_argument("--change-date", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="with --review-measures, also split rates and "
                             "percentiles before and after this UTC date")
    args = parser.parse_args()

    if args.review_measures:
        sys.exit(run_review_measures(args.change_date, load_capture_module()))

    codex_home = os.path.dirname(CODEX_SESSIONS_ROOT)
    has_codex = (os.path.isdir(CODEX_SESSIONS_ROOT)
                 or os.path.isdir(os.path.join(codex_home, "archived_sessions")))
    if not os.path.isdir(TRANSCRIPTS_ROOT) and (args.session or not has_codex):
        print(f"transcripts dir not found: {TRANSCRIPTS_ROOT}", file=sys.stderr)
        sys.exit(1)

    # Yesterday, not today: a day is only immutable once it has
    # ended.
    # Sampling 2026-07-24 at 21:49 that day read $49; the closed
    # day was $413.
    last_closed_day = (date.today() - timedelta(days=1)).isoformat()

    if args.backfill:
        run_backfill(args, last_closed_day)
        return

    if args.day:
        if args.day > last_closed_day:
            print(f"refusing to snapshot {args.day}: the day has not closed "
                  f"(last closed day is {last_closed_day}).", file=sys.stderr)
            sys.exit(1)
        codex = read_codex_days([args.day], args)[args.day]
        path, total, status = snapshot_day(args.day, args.top, codex=codex)
        print(f"{args.day}  ${total:,.2f}  ccusage:{status}  ->  {path}")
        return

    if args.session:
        # One session's own transcripts, not a date window - the
        # far bound is unbounded (float("inf")) so a session
        # spanning multiple calendar days is captured whole.
        #
        # Never touches snapshot_day()/run_backfill(): a
        # mid-session read is inherently partial and must not be
        # mistaken for the immutable closed-day record those two
        # produce.
        main_path, subagent_files = find_session_transcripts(args.session)
        if main_path is None:
            exit_session_not_found(args.session)
        result = aggregate([main_path], subagent_files, 0, float("inf"))
        print(json.dumps(build_payload(result, args.top), indent=2))
        return

    run_window_report(args)


def run_window_report(args):
    """Ad-hoc window: a human-readable read of recent
    activity, Claude transcripts and Codex rollouts side by
    side.

    It deliberately cannot snapshot - an overlapping,
    variable-length window is exactly the unit the per-day
    record replaced.
    """
    until_epoch = time.time()
    since_epoch = until_epoch - args.days * 86400
    main_files, subagent_files = find_transcripts(since_epoch)
    result = aggregate(main_files, subagent_files, since_epoch, until_epoch)
    try:
        codex = read_codex_usage(
            sessions_root=CODEX_SESSIONS_ROOT,
            since_epoch=since_epoch, until_epoch=until_epoch)
    except CodexLayoutError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    if args.json:
        payload = build_payload(result, args.top)
        payload["codex"] = codex
        print(json.dumps(payload, indent=2))
    else:
        print(f"window: last {args.days} days · files: {len(main_files)} main + "
              f"{len(subagent_files)} subagent\n")
        render_text(result, args.top)
        print(f"\nCodex: {codex['sessions']} sessions, "
              f"{codex['total_tokens']:,} tokens")


if __name__ == "__main__":
    main()
