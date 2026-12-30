#!/usr/bin/env python3
# audit-codex-session - Report on one Codex CLI session.
# Usage: python3 audit-codex-session.py [sid] [-o directory]
# stdin: unused. stdout: absolute HTML path.
# Exit: 3 for a missing session, 1 for an audit error.

import argparse
import os
import runpy
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

from audit_time import merge_intervals, percentages_summing_to_100

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS.parents[2] / "lib" / "review" / "scripts"))
from usage_report_codex import CodexLayoutError, iter_rollout_paths
from usage_report_codex_daily import CodexDay, add_rollout_usage, ratio, skill_events_by_thread
from usage_report_codex_rollouts import projection_messages, read_rollout
from usage_report_codex_skills import read_skill_export
from usage_report_core import local_day
from codex_subagents import descendant_rollouts, read_rollout_metadata

SESSION_NOT_FOUND = 3
SUMMARY_LIMIT = 1000


def session_paths(*, home, sid):
    paths = [Path(path) for folder in ("sessions", "archived_sessions")
             for path in iter_rollout_paths(home / folder)]
    for path in paths:
        if not path.stem.endswith(f"-{sid}"):
            continue
        metadata = read_rollout_metadata(path)
        if metadata is None:
            raise CodexLayoutError(path, "session metadata could not be read")
        if metadata.thread_id != sid:
            continue
        children = descendant_rollouts(paths, parent_thread_id=sid)
        return path, [child for child, _ in children]
    return None


def session_rollouts(*, home, sid):
    paths = session_paths(home=home, sid=sid)
    if paths is None:
        return None
    root, children = paths
    return read_rollout(root, allow_incomplete_tail=True), [
        read_rollout(child, allow_incomplete_tail=True) for child in children
    ]


def session_cost(*, root, children, skill_export):
    root = replace(root, role=None)
    rollouts = {rollout.thread: rollout for rollout in (root, *children)}
    exported = skill_events_by_thread(rollouts, skill_export)
    events = {thread: exported.get(thread, ()) for thread in rollouts}
    day_names = {local_day(usage.epoch) for rollout in rollouts.values() for usage in rollout.usage}
    day_names.update(local_day(epoch) for rows in events.values() for _, _, _, epoch in rows)
    days = {day: CodexDay(day) for day in sorted(day_names)}
    for rollout in rollouts.values():
        add_rollout_usage(days, rollout, rollouts, events)

    tokens, models, unpriced, skill_loads = (Counter() for _ in range(4))
    skill_costs: dict[str, float] = {}
    agents = {child.role: Counter() for child in children}
    for child in children:
        agents[child.role]["runs"] += 1
    for day in days.values():
        tokens.update(day.tokens)
        models.update(day.models)
        unpriced.update(day.unpriced)
        for role, usage in day.agents.items():
            agents[role]["cost"] += usage["cost"]
        for skill, usage in day.skills.items():
            skill_loads[skill] += usage["invocations"]
        for skill, costs in day.skill_costs.items():
            skill_costs[skill] = skill_costs.get(skill, 0.0) + costs[root.thread]

    main_cost = sum(day.main_cost for day in days.values())
    subagent_cost = sum(day.subagent_cost for day in days.values())
    tokens.pop("total_tokens", None)
    return {
        "vendor": "codex", "total": main_cost + subagent_cost,
        "main_cost": main_cost, "subagent_cost": subagent_cost, "tokens": dict(tokens),
        "by_model": dict(models), "by_subagent_type": agents, "unpriced_tokens": unpriced,
        "by_skill": skill_costs, "skill_loads": skill_loads,
        "cache_hit_rate": ratio(tokens["cached_input_tokens"], tokens["input_tokens"]),
        "compactions": len(root.compactions) + sum(len(child.compactions) for child in children),
        "kpis": {"interruptions": len(root.interruptions)},
    }


def recorded_turns(rollout):
    intervals = [(start, end) for start, end, _ in rollout.intervals if start <= end]
    last_event = max(rollout.activity, default=rollout.spawned)
    intervals.extend((start, last_event) for start in rollout.starts.values() if start <= last_event)
    return merge_intervals(intervals)


def interval_seconds(intervals):
    return sum(end - start for start, end in intervals)


def time_partition(*, root, children):
    spans = [(min(r.activity, default=r.spawned), max(r.activity, default=r.spawned))
             for r in (root, *children)]
    wall_seconds = max(end for _, end in spans) - min(start for start, _ in spans)
    worker_turns = [span for child in children for span in recorded_turns(child)]
    agent_occupied = interval_seconds(merge_intervals(worker_turns))
    all_turns = interval_seconds(merge_intervals(recorded_turns(root) + worker_turns))
    seconds = {"main_turn": all_turns - agent_occupied, "agent_occupied": agent_occupied,
               "unattributed": max(0, wall_seconds - all_turns)}
    percentages = percentages_summing_to_100(seconds, wall_seconds)
    return {
        "wall_clock_seconds": wall_seconds,
        "buckets": {name: {"seconds": duration, "pct": percentages[name]}
                    for name, duration in seconds.items()},
        "agent_hours_vs_wall_clock_occupied": {
            "agent_hours_seconds": interval_seconds(worker_turns),
            "wall_clock_occupied_seconds": agent_occupied,
        },
    }


def money_findings(cost):
    findings = ["USD estimates use the same rate table as usage-audit."]
    for name, tokens in sorted(cost["unpriced_tokens"].items()):
        findings.append(f"Excluded from the dollar estimate: {name} ({tokens:,} tokens).")
    skills = cost["by_skill"]
    loads = cost["skill_loads"]
    for name, count in loads.most_common():
        estimate = f"${skills[name]:.4f} estimated across" if name in skills else "cost unavailable for"
        findings.append(f"Skill {name} · {estimate} {count} observed load{'s' if count != 1 else ''}.")
    if loads:
        findings.append("Skill costs overlap with model and subagent totals. Coverage follows recorded skill loads.")
    else:
        findings.append("No skill loads were found in the available records.")
    return findings


def session_narrative(*, root, children, cost, notes):
    work = []
    if root.last_completed_summary:
        summary = root.last_completed_summary.strip()
        excerpt = summary if len(summary) <= SUMMARY_LIMIT else summary[:SUMMARY_LIMIT] + "…"
        work.append(f"Last recorded completion summary: {excerpt}")
    status = ["A main turn was still open at the last recorded event." if root.starts
              else "The transcript showed no open main turn at the last recorded event."]
    for rollout in (root, *children):
        if rollout.has_incomplete_tail:
            status.append(f"Skipped a partial final record in {rollout.thread}.")
    recommendations = [
        "Review unpriced models before using the dollar total for comparisons."
    ] if cost["unpriced_tokens"] else []
    return {"sections": [
        {"section": "money", "headline": "Estimated Codex API cost", "findings": money_findings(cost)},
        {"section": "time", "headline": "Time covered by recorded Codex turns",
         "findings": ["Overlapping main and subagent turns count toward subagent occupancy.",
                      "Open turns are measured through their latest logged event. Gaps are unattributed."]},
        {"section": "work", "headline": f"{len(root.intervals)} closed main turns, "
                                         f"{len(children)} recorded subagent threads",
         "findings": work or ["The transcript had no completed-turn summary."]},
        {"section": "status", "headline": "Transcript status", "findings": status + notes},
        {"section": "recommendations", "headline": "Follow-up for this session",
         "findings": recommendations or ["No follow-up was identified by the transcript checks."]},
    ]}


def write_session_report(*, home, root, children, out_dir):
    notes = []
    try:
        skill_export = read_skill_export(os.environ.get("USAGE_AUDIT_CODEX_SKILLS") or None)
    except (OSError, ValueError, KeyError, TypeError) as error:
        skill_export = None
        notes.append(f"Skill export unavailable. Used transcript skill loads. {error}")
    cost = session_cost(root=root, children=children, skill_export=skill_export)
    if not root.has_message_source:
        messages, error = projection_messages(home / "sessions")
        if error:
            notes.append(f"Codex user message projection unavailable. {error}")
        if root.thread in messages:
            root.messages = messages[root.thread]
            root.has_message_source = True
    if root.has_message_source:
        cost["kpis"]["user_messages"] = len(root.messages)

    timeline = {"sid": root.thread, "time_partition": time_partition(root=root, children=children)}
    narrative = session_narrative(root=root, children=children, cost=cost, notes=notes)
    renderer = runpy.run_path(str(SCRIPTS / "render-session-audit.py"))
    return renderer["write_audit_html"](cost, timeline, narrative, out_dir)


def main():
    parser = argparse.ArgumentParser(description="Render a one-session Codex CLI audit.")
    parser.add_argument("sid", nargs="?", default=os.environ.get("CODEX_THREAD_ID")
                        or os.environ.get("CODEX_SESSION_ID"))
    parser.add_argument("-o", "--out-dir", type=Path, default=Path.cwd())
    args = parser.parse_args()
    if not args.sid:
        print("Pass a session ID or run from a Codex CLI session.", file=sys.stderr)
        return 1
    home = Path(os.environ.get("CODEX_HOME") or "~/.codex").expanduser().resolve()
    try:
        session = session_rollouts(home=home, sid=args.sid)
        if session is None:
            print(f"Codex session {args.sid!r} not found under {home}.", file=sys.stderr)
            return SESSION_NOT_FOUND
        root, children = session
        path = write_session_report(home=home, root=root, children=children,
                                    out_dir=args.out_dir.resolve())
    except (OSError, CodexLayoutError) as error:
        print(error, file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
