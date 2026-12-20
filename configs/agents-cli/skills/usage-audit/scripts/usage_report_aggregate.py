# usage_report_aggregate - Rolls every transcript in a window up
# into one result, and shapes that result into the JSON payload
# shared by --json and --snapshot.
#
# Split out of claude-usage-report.py, which re-exports every
# public name here, so callers keep importing them from that
# script.

import os
from collections import defaultdict
from datetime import datetime

from usage_report_core import (
    PERSONAL_REPOS, REPO_CLASSES, TOKEN_KINDS, work_placeholder)
from usage_report_scan import (
    attribute_subagent, collect_agent_spawns, scan_transcript,
    span_owner)


def merge_common(result, stats, side):
    """Fold one transcript's family/day/token/char counters into
    the aggregate."""
    result["api_calls"][side] += stats["api_calls"]
    result["thinking_blocks"] += stats["thinking_blocks"]
    result["text_blocks"] += stats["text_blocks"]
    for family, cost in stats["by_family"].items():
        result["by_family"][family] += cost
    for model, cost in stats["by_model"].items():
        result["by_model"][model] += cost
    for day, cost in stats["by_day"].items():
        result["by_day"][day][side] += cost
    merge_repo_classes(result, stats, side)
    for kind in TOKEN_KINDS:
        result["tokens"][kind] += stats["tokens"][kind]


def merge_repo_classes(result, stats, side):
    """Fold one transcript's per-half spend into the aggregate.

    A subagent inherits the cwd it was spawned from, so its
    spend lands under the parent's repo - delegating work never
    moves cost out of the half that has to answer for it.

    The subagent share is kept as its own running total rather
    than left to be inferred, because the day-level subagent
    share cannot be split back out per half once the two are
    summed together.
    """
    for cls, cost in stats["by_repo_class"].items():
        result["by_repo_class"][cls]["cost"] += cost
        if side == "sub":
            result["by_repo_class"][cls]["subagent_cost"] += cost


def new_marginal_counters():
    """Zeroed by_skill_marginal counters, for a row or for one
    of its halves."""
    return {"dedicated_sessions": 0, "dedicated_cost": 0.0,
            "mixed_sessions": 0, "mixed_cost_estimate": 0.0}


def session_repo_class(stats):
    """The single half a whole session counts under.

    Skill rows are per session, so splitting them per record
    would need a denominator no session-level counter has.
    Across 328 transcripts over 14 days not one spanned both
    halves, so charging the whole session to its costliest
    half costs nothing measurable and keeps the split summing
    back to the row it refines.

    Ties break toward work, matching repo_class()'s own bias:
    over-reporting the work half can only make the KPI it
    feeds read worse, never better.
    """
    by_class = stats["by_repo_class"]
    if not by_class:
        return "work"
    return max(by_class.items(), key=lambda kv: (kv[1], kv[0]))[0]


def session_duration(stats):
    """Wall-clock seconds from first to last record (includes
    idle gaps)."""
    if stats["first_epoch"] is None or stats["last_epoch"] is None:
        return 0.0
    return max(0.0, stats["last_epoch"] - stats["first_epoch"])


def add_token_counts(target, *sources):
    """Add the per-kind token counts of every source into
    `target`."""
    for kind in TOKEN_KINDS:
        target[kind] += sum(source[kind] for source in sources)


def new_repo_class_row():
    return {"cost": 0.0, "subagent_cost": 0.0,
            "user_messages": 0, "interruptions": 0}


def new_skill_half():
    return {"cost": 0.0, "invocations": 0, "sessions": 0}


def new_skill_row():
    """One by_skill row.

    Its by_repo_class holds the same overlapping figures,
    refined to the half each session ran in. A skill that only
    ever fires while tuning this config must not read as a cost
    of shipping, and the row alone cannot say.
    """
    return {
        "cost": 0.0, "invocations": 0, "sessions": 0,
        "compactions": 0, "interruptions": 0,
        "tokens": dict.fromkeys(TOKEN_KINDS, 0),
        "by_repo_class": defaultdict(new_skill_half),
    }


def new_marginal_row():
    return dict(new_marginal_counters(),
                by_repo_class=defaultdict(new_marginal_counters))


def new_ab_arm():
    return {"trials": 0, "sessions": 0, "cost": 0.0,
            "tokens": dict.fromkeys(TOKEN_KINDS, 0), "overrides": 0}


def new_subagent_session():
    """Per parent session: what its subagents cost.

    by_spawn is [(spawn record_index or None, cost)], one entry
    per subagent run - by_skill_marginal uses spawn_index to
    place each subagent's cost into the skill span it was
    spawned in.
    """
    return {"cost": 0.0, "runs": 0,
            "tokens": dict.fromkeys(TOKEN_KINDS, 0),
            "by_spawn": []}


def new_result():
    """The zeroed aggregate that aggregate() fills.

    by_model is per exact model, so a snapshot can be reconciled
    against ccusage's modelBreakdowns without re-deriving which
    family each model belongs to.

    by_repo_class is work vs tooling spend, plus the human
    touches spent on each. Only the work half has a merged-PR
    denominator, so dividing TOTAL spend by PRs measured which
    repo the day was spent in more than how well it went.

    by_skill_marginal partitions each session's cost across the
    skills it invoked instead of letting rows overlap - see
    the dedicated/mixed split in add_marginal().

    ab_tests[experiment][arm] holds that arm's
    trials/sessions/cost/tokens/overrides. ab_contaminated
    [experiment] counts sessions that carried 2+ arms of the
    SAME experiment, whose cost is excluded from every arm
    rather than misattributed to one.
    """
    return {
        "main_cost": 0.0,
        "subagent_cost": 0.0,
        "by_family": defaultdict(float),
        "by_model": defaultdict(float),
        "by_day": defaultdict(lambda: {"main": 0.0, "sub": 0.0}),
        "by_repo_class": defaultdict(new_repo_class_row),
        "by_subagent_type": defaultdict(lambda: {"cost": 0.0, "runs": 0}),
        "by_skill": defaultdict(new_skill_row),
        "by_skill_marginal": defaultdict(new_marginal_row),
        "ab_tests": defaultdict(lambda: defaultdict(new_ab_arm)),
        "ab_contaminated": defaultdict(int),
        "sessions": [],
        "subagents_per_session": defaultdict(new_subagent_session),
        "api_calls": {"main": 0, "sub": 0},
        "tokens": dict.fromkeys(TOKEN_KINDS, 0),
        "thinking_blocks": 0,
        "text_blocks": 0,
        "user_messages": 0,
        "interruptions": 0,
        "compactions": 0,
        "session_seconds": 0.0,
    }


def add_subagent(result, path, stats, spawns):
    """Fold one subagent transcript into the aggregate."""
    result["subagent_cost"] += stats["cost"]
    merge_common(result, stats, "sub")
    parent = path.split("/subagents/")[0] + ".jsonl"
    per_session = result["subagents_per_session"][parent]
    per_session["cost"] += stats["cost"]
    per_session["runs"] += 1
    add_token_counts(per_session["tokens"], stats["tokens"])
    spawn_type, spawn_index = attribute_subagent(
        path, stats["first_prompt"], spawns.get(parent, []))
    by_type = result["by_subagent_type"][spawn_type]
    by_type["cost"] += stats["cost"]
    by_type["runs"] += 1
    per_session["by_spawn"].append((spawn_index, stats["cost"]))


def add_human_touches(result, stats):
    """Fold a main session's human turns into the aggregate.

    Human turns belong to main sessions only: a subagent's
    "user" records are its spawn prompt and tool results, so
    counting them inflates every divisor.
    """
    result["user_messages"] += stats["user_messages"]
    result["interruptions"] += stats["interruptions"]
    for cls, touches in stats["touches_by_repo_class"].items():
        row = result["by_repo_class"][cls]
        row["user_messages"] += touches["user_messages"]
        row["interruptions"] += touches["interruptions"]


def add_skill_rows(result, stats, subagents, session_class):
    """Fold a session into the by_skill row of every skill it
    invoked.

    A session counts under EVERY skill it invoked, so by_skill
    rows overlap and don't sum to the total - they isolate,
    not partition.
    """
    cost = stats["cost"] + subagents["cost"]
    for skill, invocation_count in stats["skills"].items():
        entry = result["by_skill"][skill]
        entry["cost"] += cost
        entry["invocations"] += invocation_count
        entry["sessions"] += 1
        entry["compactions"] += stats["compactions"]
        entry["interruptions"] += stats["interruptions"]
        add_token_counts(entry["tokens"], stats["tokens"], subagents["tokens"])
        half = entry["by_repo_class"][session_class]
        half["cost"] += cost
        half["invocations"] += invocation_count
        half["sessions"] += 1


def split_unplaced(mixed, skills, sub_cost):
    """Split the cost of a subagent whose spawn call is unknown.

    Its span is undeterminable, so it is split like messages:
    proportional to each skill's message-cost share already
    assigned.
    """
    total_assigned = sum(mixed.values())
    for skill in skills:
        share = (mixed[skill] / total_assigned if total_assigned
                 else 1 / len(skills))
        mixed[skill] += sub_cost * share


def mixed_cost_by_skill(stats, subagents, skills):
    """Each skill's cost in a session that invoked 2+ skills.

    Each skill owns everything from its invocation event up to
    the next invocation (of any skill). Cost before the first
    invocation is excluded from all skills, same as an
    unattributed setup cost - and so is a subagent spawned
    before the first invocation.
    """
    events = sorted(stats["skill_events"], key=lambda e: e[0])
    event_indices = [e[0] for e in events]
    mixed = defaultdict(float)
    for record_index, cost in stats["message_costs"]:
        owner = span_owner(events, event_indices, record_index)
        if owner is not None:
            mixed[owner] += cost
    for spawn_index, sub_cost in subagents["by_spawn"]:
        if spawn_index is None:
            split_unplaced(mixed, skills, sub_cost)
            continue
        owner = span_owner(events, event_indices, spawn_index)
        if owner is not None:
            mixed[owner] += sub_cost
    return mixed


def add_marginal(result, stats, subagents, session_class):
    """Fold a session into by_skill_marginal.

    A session with exactly one distinct skill is "dedicated" to
    it - its whole cost (session + subagents) is a clean,
    non-overlapping signal.

    A session with 2+ distinct skills is "mixed" - split its
    cost by invocation span instead of double-counting it under
    every skill.

    A session with zero skills invoked has nothing to
    attribute.
    """
    skills = list(stats["skills"].keys())
    if len(skills) == 1:
        marginal = result["by_skill_marginal"][skills[0]]
        dedicated_cost = stats["cost"] + subagents["cost"]
        marginal["dedicated_sessions"] += 1
        marginal["dedicated_cost"] += dedicated_cost
        half = marginal["by_repo_class"][session_class]
        half["dedicated_sessions"] += 1
        half["dedicated_cost"] += dedicated_cost
    elif len(skills) >= 2:
        mixed = mixed_cost_by_skill(stats, subagents, skills)
        for skill in skills:
            marginal = result["by_skill_marginal"][skill]
            skill_cost = mixed.get(skill, 0.0)
            marginal["mixed_sessions"] += 1
            marginal["mixed_cost_estimate"] += skill_cost
            half = marginal["by_repo_class"][session_class]
            half["mixed_sessions"] += 1
            half["mixed_cost_estimate"] += skill_cost


def add_ab_trials(result, stats, subagents):
    """Fold a session's [ABTest] markers into the aggregate.

    This session's full cost (+ its subagents') attributes to
    each arm it carries, per experiment - a session with
    unrelated experiments A and B contributes its whole cost to
    both.

    A session carrying 2+ arms of the SAME experiment can't be
    trusted to pick one, so it's tallied as contaminated
    instead of split.
    """
    trials_by_experiment = defaultdict(list)
    for trial in stats["ab_trials"]:
        trials_by_experiment[trial["experiment"]].append(trial)
    for experiment, trials in trials_by_experiment.items():
        if len({trial["arm"] for trial in trials}) > 1:
            result["ab_contaminated"][experiment] += 1
            continue
        arm_stats = result["ab_tests"][experiment][trials[0]["arm"]]
        arm_stats["trials"] += len(trials)
        arm_stats["sessions"] += 1
        arm_stats["cost"] += stats["cost"] + subagents["cost"]
        arm_stats["overrides"] += sum(1 for trial in trials if trial["override"])
        add_token_counts(arm_stats["tokens"], stats["tokens"], subagents["tokens"])


def session_row(path, stats, duration):
    """The per-session summary row that top_sessions ranks."""
    tokens = stats["tokens"]
    priced_input = (tokens["cache_read"] + tokens["input"]
                    + tokens["cache_write_5m"] + tokens["cache_write_1h"])
    return {
        "path": path,
        "title": stats["title"],
        "cost": stats["cost"],
        "api_calls": stats["api_calls"],
        "duration_s": duration,
        "compactions": stats["compactions"],
        "user_messages": stats["user_messages"],
        "interruptions": stats["interruptions"],
        "tokens": dict(tokens),
        "cache_hit_rate": tokens["cache_read"] / priced_input if priced_input else 0.0,
        "skills": dict(sorted(stats["skills"].items())),
    }


def add_main_session(result, path, stats):
    """Fold one main-session transcript into the aggregate."""
    result["main_cost"] += stats["cost"]
    merge_common(result, stats, "main")
    duration = session_duration(stats)
    add_human_touches(result, stats)
    result["compactions"] += stats["compactions"]
    result["session_seconds"] += duration
    subagents = result["subagents_per_session"].get(path) or new_subagent_session()
    session_class = session_repo_class(stats)
    add_skill_rows(result, stats, subagents, session_class)
    add_marginal(result, stats, subagents, session_class)
    add_ab_trials(result, stats, subagents)
    result["sessions"].append(session_row(path, stats, duration))


def aggregate(main_files, subagent_files, since_epoch, until_epoch):
    """Cost, token and counter rollups over every transcript in
    the window.

    One billing-key set serves the whole run: a response is
    billed once no matter how many files or how many content
    blocks it appears across.

    find_transcripts() only lower-bounds by mtime, so a file can
    hold no record inside this window at all. A transcript with
    no priced response (api_calls == 0) is skipped:

    - For a subagent, "runs" then counts invocations that did
      work rather than every file passing the mtime filter.

    - For a main session, session_count reads as "sessions
      active on this day", not "sessions from this day
      forward".

    - A main file with a queued prompt but no API response also
      carries a "user" record and no usage, which would inflate
      user_messages and deflate cost_per_user_message.
    """
    spawns = collect_agent_spawns(main_files)
    result = new_result()
    seen_messages = set()
    for path in subagent_files:
        stats = scan_transcript(path, since_epoch, until_epoch, seen_messages)
        if stats["api_calls"] == 0:
            continue
        add_subagent(result, path, stats, spawns)
    for path in main_files:
        stats = scan_transcript(path, since_epoch, until_epoch, seen_messages)
        if stats["api_calls"] == 0:
            continue
        add_main_session(result, path, stats)
    return result


def derived_metrics(result):
    """Ratios and KPI-level rollups computed from the raw
    aggregate."""
    tokens = result["tokens"]
    priced_input = (tokens["cache_read"] + tokens["input"]
                    + tokens["cache_write_5m"] + tokens["cache_write_1h"])
    assistant_blocks = result["thinking_blocks"] + result["text_blocks"]
    grand = result["main_cost"] + result["subagent_cost"]
    return {
        "cache_hit_rate": tokens["cache_read"] / priced_input if priced_input else 0.0,
        "thinking_block_share": result["thinking_blocks"] / assistant_blocks if assistant_blocks else 0.0,
        "session_count": len(result["sessions"]),
        "session_hours": result["session_seconds"] / 3600,
        "api_calls": result["api_calls"]["main"] + result["api_calls"]["sub"],
        "cost_per_user_message": grand / result["user_messages"] if result["user_messages"] else 0.0,
    }


def skill_halves(row, per_half):
    """One skill row's counters split per half, both halves
    always present.

    Emitting the empty half rather than omitting it keeps every
    consumer on one shape, so reading a skill that never ran in
    a half needs no guard.
    """
    return {cls: per_half(row["by_repo_class"][cls]) for cls in REPO_CLASSES}


def payload_kpis(result, derived, grand, observed_days):
    return {
        "cost_per_day": round(grand / observed_days, 2),
        "user_messages": result["user_messages"],
        "interruptions": result["interruptions"],
        "session_hours": round(derived["session_hours"], 1),
        "cost_per_user_message": round(derived["cost_per_user_message"], 2),
    }


def payload_repo_classes(result):
    """Every class emitted even at zero, so a day with no
    tooling spend reads apart from one never split at all."""
    return {
        cls: {"cost": round(result["by_repo_class"][cls]["cost"], 2),
              "subagent_cost": round(
                  result["by_repo_class"][cls]["subagent_cost"], 2),
              "user_messages": result["by_repo_class"][cls]["user_messages"],
              "interruptions": result["by_repo_class"][cls]["interruptions"]}
        for cls in REPO_CLASSES}


def payload_skills(result):
    """Rows overlap - a session counts under every skill it
    invoked."""
    return {
        k: {"cost": round(v["cost"], 2), "invocations": v["invocations"],
            "sessions": v["sessions"], "compactions": v["compactions"],
            "interruptions": v["interruptions"], "tokens": dict(v["tokens"]),
            "by_repo_class": skill_halves(v, lambda h: {
                "cost": round(h["cost"], 2),
                "invocations": h["invocations"],
                "sessions": h["sessions"]})}
        for k, v in sorted(result["by_skill"].items(),
                           key=lambda kv: -kv[1]["cost"])}


def payload_skills_marginal(result):
    """Non-overlapping counterpart to by_skill - dedicated_cost
    is exact, mixed_cost_estimate is a span-based approximation
    (see render_text)."""
    return {
        k: {"dedicated_sessions": v["dedicated_sessions"],
            "dedicated_cost": round(v["dedicated_cost"], 2),
            "mixed_sessions": v["mixed_sessions"],
            "mixed_cost_estimate": round(v["mixed_cost_estimate"], 2),
            "by_repo_class": skill_halves(v, lambda h: {
                "dedicated_sessions": h["dedicated_sessions"],
                "dedicated_cost": round(h["dedicated_cost"], 2),
                "mixed_sessions": h["mixed_sessions"],
                "mixed_cost_estimate": round(h["mixed_cost_estimate"], 2)})}
        for k, v in sorted(result["by_skill_marginal"].items(),
                           key=lambda kv: -(kv[1]["dedicated_cost"] + kv[1]["mixed_cost_estimate"]))
    }


def payload_top_sessions(result, top_n):
    ranked_sessions = sorted(result["sessions"], key=lambda s: -s["cost"])[:top_n]
    return [{
        "path": s["path"],
        "title": s["title"],
        "cost": round(s["cost"], 2),
        "subagent_cost": round(result["subagents_per_session"].get(s["path"], {"cost": 0.0})["cost"], 2),
        "api_calls": s["api_calls"],
        "duration_hours": round(s["duration_s"] / 3600, 1),
        "compactions": s["compactions"],
        "user_messages": s["user_messages"],
        "interruptions": s["interruptions"],
        "tokens": s["tokens"],
        "cache_hit_rate": round(s["cache_hit_rate"], 3),
        "skills": s["skills"],
    } for s in ranked_sessions]


# How each personal repo's checkout ends once Claude Code
# encodes its path into a project directory name, where `/`
# and `.` both become `-`.
PERSONAL_REPO_BY_PROJECT_SUFFIX = {
    "-" + name.replace("/", "-").replace(".", "-"): name
    for name in PERSONAL_REPOS}


def snapshot_project_name(project):
    """The name a committed snapshot writes for an encoded
    project directory.

    - A directory ending in a personal repo's name becomes
      that bare name. The encoded name joins every path
      segment with `-`, so the parent segments may still
      name the employer, as in `-Users-dev-other-org-tmux`.
    - Any other directory may spell out a work repo, so it
      becomes a stable placeholder.
    """
    for suffix, name in PERSONAL_REPO_BY_PROJECT_SUFFIX.items():
        if project.endswith(suffix):
            return name
    return work_placeholder(project)


def snapshot_session_row(row):
    """A top_sessions row as a committed snapshot holds it.

    A title is free text that can name the employer from any
    repo, so no snapshot row keeps one; the viewer falls back
    to the session id.

    The project directory is renamed whatever the session
    spent there. A personal repo's worktree has a longer name
    and gets the placeholder, which hides more than needed
    but never leaks. The session file name stays, since the
    viewer reads the id from it.
    """
    project_dir, session_file = os.path.split(row["path"])
    root, project = os.path.split(project_dir)
    path = os.path.join(root, snapshot_project_name(project), session_file)
    return dict(row, title="", path=path)


def snapshot_top_sessions(result, top_n):
    """payload_top_sessions() as a committed snapshot holds
    it."""
    return [snapshot_session_row(row)
            for row in payload_top_sessions(result, top_n)]


def payload_ab_tests(result):
    return {
        experiment: {
            arm: {
                "trials": v["trials"], "sessions": v["sessions"],
                "cost": round(v["cost"], 2), "tokens": dict(v["tokens"]),
                "overrides": v["overrides"],
            }
            for arm, v in sorted(arms.items(), key=lambda kv: -kv[1]["cost"])
        }
        for experiment, arms in result["ab_tests"].items()
    }


def build_payload(result, top_n, day=None, coverage="complete", reconciliation=None):
    """The machine-readable aggregate - shared by --json and
    --snapshot.

    `day` set marks a single closed local calendar day (the
    committed snapshot unit); left None it is an ad-hoc
    rolling window, which never gets snapshotted.
    `coverage` is "complete" when transcripts for the period
    are still on disk, "partial" on the retention-floor day
    itself, whose earlier sessions are gone while its later
    ones survive, and "unretained" once the whole day was
    pruned - an unretained day reads $0 but means
    "unmeasurable", not "idle", so no reader mistakes deleted
    history for a day off.
    `reconciliation` is the ccusage token cross-check, present
    on snapshots only - an ad-hoc window has no day for
    ccusage to be asked about. Carried IN the snapshot so a day
    stays auditable years later: a reader can tell a figure
    that was cross-checked from one written while ccusage was
    missing or drifting.

    The per-day KPI divides by the days actually observed,
    never a nominal window length. The old code divided by
    --days N while the cost spanned N+1 buckets (the cutoff
    lands mid-day, making the oldest bucket partial), which
    had inflated the 2026-07-19 snapshot's headline KPI 2x
    ($571.22 reported vs $285.61 true).
    """
    grand = result["main_cost"] + result["subagent_cost"]
    derived = derived_metrics(result)
    observed_days = len(result["by_day"]) or 1
    payload = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "day": day,
        "coverage": coverage,
        "observed_days": observed_days,
        "kpis": payload_kpis(result, derived, grand, observed_days),
        "total": round(grand, 2),
        "main_cost": round(result["main_cost"], 2),
        "subagent_cost": round(result["subagent_cost"], 2),
        "api_calls": dict(result["api_calls"]),
        "compactions": result["compactions"],
        "session_count": derived["session_count"],
        "cache_hit_rate": round(derived["cache_hit_rate"], 3),
        "thinking_blocks": result["thinking_blocks"],
        "text_blocks": result["text_blocks"],
        "thinking_block_share": round(derived["thinking_block_share"], 3),
        "tokens": dict(result["tokens"]),
        "by_family": {k: round(v, 2) for k, v in result["by_family"].items()},
        "by_model": {k: round(v, 2) for k, v in
                     sorted(result["by_model"].items(), key=lambda kv: -kv[1])},
        "by_day": {day: {k: round(v, 2) for k, v in split.items()}
                   for day, split in sorted(result["by_day"].items())},
        "by_repo_class": payload_repo_classes(result),
        "by_subagent_type": {k: {"cost": round(v["cost"], 2), "runs": v["runs"]}
                             for k, v in result["by_subagent_type"].items()},
        "by_skill": payload_skills(result),
        "by_skill_marginal": payload_skills_marginal(result),

        # A day-keyed payload is the snapshot committed to the
        # public repo; an ad-hoc window is only printed, and
        # keeps the names for the reader auditing their spend.
        "top_sessions": (payload_top_sessions(result, top_n) if day is None
                         else snapshot_top_sessions(result, top_n)),
    }
    if reconciliation is not None:
        payload["reconciliation"] = reconciliation

    # Only present when at least one [ABTest] marker was found -
    # mirrors render_text's gate so a marker-free window's JSON
    # stays unchanged too.
    if result["ab_tests"] or result["ab_contaminated"]:
        payload["ab_tests"] = payload_ab_tests(result)
        if result["ab_contaminated"]:
            payload["ab_tests_contaminated_sessions"] = dict(result["ab_contaminated"])
    return payload
