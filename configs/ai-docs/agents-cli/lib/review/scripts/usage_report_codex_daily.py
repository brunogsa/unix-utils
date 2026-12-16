from collections import Counter, defaultdict

from usage_report_codex_prices import pricing_day, response_cost
from usage_report_codex_rollouts import scan_rollouts
from usage_report_codex_skills import read_skill_export
from usage_report_core import local_day, repo_class


def codex_days(*, sessions_root, bounds, top_n, skills_path):
    first_epoch = min(start for start, _ in bounds.values())
    rollouts, floor, problems, projection_error = scan_rollouts(sessions_root, first_epoch)
    try:
        skill_export = read_skill_export(skills_path)
    except (OSError, ValueError, KeyError, TypeError) as error:
        skill_export = None
        problems_with_skills = [f"Codex skill export: {error}"]
    else:
        problems_with_skills = []
    events_by_thread = skill_events_by_thread(rollouts, skill_export)
    days = {day: CodexDay(day) for day in bounds}
    for rollout in rollouts.values():
        add_rollout(days, bounds, rollout, rollouts, events_by_thread)
    for day, totals in days.items():
        totals.skill_coverage = skill_coverage(
            bounds=bounds[day], skill_export=skill_export,
            has_local_events=bool(totals.skills or totals.skill_costs),
        )
        totals.coverage = coverage(day, floor, bool(problems))
    warnings = problems + problems_with_skills
    if projection_error:
        warnings.append(projection_error)
    return {day: totals.payload(top_n) for day, totals in days.items()}, warnings


def coverage(day, floor, has_problems):
    if has_problems:
        return "partial"
    if floor is None or day < floor:
        return "unavailable"
    return "partial" if day == floor else "complete"


def skill_coverage(*, bounds, skill_export, has_local_events):
    if skill_export is not None:
        start, end = bounds
        export_start, export_end, _ = skill_export
        if export_start <= start and end <= export_end:
            return "complete"
        if export_start < end and start < export_end:
            return "partial"
    return "partial" if has_local_events else "unavailable"


def skill_events_by_thread(rollouts, skill_export):
    start, end, exported = skill_export or (0, 0, {})
    events = {thread: list(rows) for thread, rows in exported.items()}
    for thread, rollout in rollouts.items():
        covered = {(turn, name) for turn, name, _, _ in events.get(thread, ())}
        for turn, name, kind, epoch in rollout_skill_events(rollout):
            if (turn, name) not in covered and not start <= epoch < end:
                events.setdefault(thread, []).append((turn, name, kind, epoch))
                covered.add((turn, name))
    return events


def rollout_skill_events(rollout):
    for kind, loads in (("explicit", rollout.explicit_skills), ("read", rollout.skill_reads)):
        for (turn, name), epoch in loads.items():
            yield turn, name, kind, epoch


def rollout_root(rollout, rollouts):
    seen = {rollout.thread}
    while rollout.parent in rollouts and rollout.parent not in seen:
        seen.add(rollout.parent)
        rollout = rollouts[rollout.parent]
    return rollout


def add_rollout_usage(days, rollout, rollouts, events_by_thread):
    events = events_by_thread.get(rollout.thread, ())
    root = rollout_root(rollout, rollouts)
    skills_by_turn = defaultdict(list)
    for turn, name, kind, epoch in events:
        day = days.get(local_day(epoch))
        if day is not None:
            day.add_skill_load(name, root)
        skills_by_turn[turn].append((name, kind, epoch))
    for usage in rollout.usage:
        day = days.get(local_day(usage.epoch))
        if day is not None:
            skills = {name for name, kind, epoch in skills_by_turn[usage.turn]
                      if kind != "read" or epoch <= usage.epoch}
            if not skills and events_by_thread and rollout.parent in rollouts:
                skills = parent_turn_skills(rollout, rollouts[rollout.parent], events_by_thread)
            day.add_usage(usage, rollout, root, skills)


def add_rollout(days, bounds, rollout, rollouts, events_by_thread):
    add_rollout_usage(days, rollout, rollouts, events_by_thread)
    root = rollout_root(rollout, rollouts)
    for field in ("messages", "interruptions", "compactions"):
        for epoch in getattr(rollout, field):
            day = days.get(local_day(epoch))
            if day is not None:
                day.add_activity(field, rollout, root)
    if rollout.role:
        return
    for day, markers in rollout.ab_markers.items():
        if day in days and markers:
            days[day].ab_markers[root.thread] = markers
    for day, duration in wall_clock_by_day(rollout, bounds):
        totals = days[day]
        totals.session(root)["duration_hours"] += duration / 3600
        totals.by_repo[repo_class(root.cwd)]["session_hours"] += duration / 3600
        if not rollout.has_message_source:
            totals.missing_messages = True


def wall_clock_by_day(rollout, bounds):
    by_day = defaultdict(list)
    for epoch in rollout.activity:
        by_day[local_day(epoch)].append(epoch)
    for day, (start, end) in bounds.items():
        active = by_day[day]
        for opened, closed, _ in rollout.intervals:
            if (opened < start or closed >= end) and opened < end and start <= closed:
                active.extend((max(start, opened), min(end, closed)))
        if active:
            yield day, max(active) - min(active)


def parent_turn_skills(rollout, parent, events_by_thread):
    turns = {turn for start, end, turn in parent.intervals if start <= rollout.spawned <= end}
    if len(turns) != 1:
        return set()
    return {name for turn, name, kind, epoch in events_by_thread.get(parent.thread, ())
            if turn in turns and (kind != "read" or epoch <= rollout.spawned)}


def ratio(numerator, denominator):
    return numerator / denominator if denominator else 0


class CodexDay:
    def __init__(self, day):
        self.day = day
        self.tokens = Counter()
        self.models = Counter()
        self.efforts = Counter()
        self.unpriced = Counter()
        self.main_cost = 0.0
        self.subagent_cost = 0.0
        self.sessions = {}
        self.agents = defaultdict(Counter)
        self.agent_threads = set()
        self.by_repo = defaultdict(Counter)
        self.skills = defaultdict(Counter)
        self.skill_sessions = defaultdict(set)
        self.skill_costs = defaultdict(lambda: defaultdict(float))
        self.skill_halves = defaultdict(set)
        self.validation = Counter()
        self.validated_threads = set()
        self.ab_markers = {}
        self.child_compactions = 0
        self.coverage = "unavailable"
        self.skill_coverage = "unavailable"
        self.missing_messages = False

    def session(self, root):
        return self.sessions.setdefault(root.thread, {
            "id": root.thread[:8], "cost": 0.0, "subagent_cost": 0.0,
            "duration_hours": 0.0, "user_messages": 0, "interruptions": 0,
            "compactions": 0, "skills": {}, "repo_class": repo_class(root.cwd),
        })

    def add_activity(self, field, rollout, root):
        if rollout.role:
            if field == "compactions":
                self.child_compactions += 1
            return
        key = "user_messages" if field == "messages" else field
        self.session(root)[key] += 1
        self.by_repo[repo_class(root.cwd)][key] += 1

    def add_skill_load(self, name, root):
        self.skills[name]["invocations"] += 1
        self.skill_sessions[name].add(root.thread)
        session = self.session(root)
        session["skills"][name] = session["skills"].get(name, 0) + 1
        self.skill_halves[name, repo_class(root.cwd)].add(root.thread)

    def add_usage(self, usage, rollout, root, skills):
        tokens = usage.tokens
        self.tokens.update(tokens)
        model_name = usage.model or "unknown"
        pricing_complete = tokens["input_tokens"] + tokens["output_tokens"] == tokens["total_tokens"]
        cost = response_cost(
            model=usage.model, tier=usage.tier, tokens=tokens,
            day=pricing_day(usage.epoch), cache_ttl=usage.cache_ttl,
        ) if pricing_complete else None
        if cost is None:
            self.unpriced[model_name] += tokens["total_tokens"]
        amount = cost or 0
        self.models[model_name] += amount
        self.efforts[usage.effort or "unknown"] += 1
        self.add_agent_usage(
            rollout=rollout, root=root, amount=amount,
            unpriced_tokens=tokens["total_tokens"] if cost is None else 0,
        )
        self.add_validation(rollout)
        for name in skills:
            self.skill_costs[name][root.thread] += amount / len(skills)

    def add_agent_usage(self, *, rollout, root, amount, unpriced_tokens):
        session = self.session(root)
        session["cost"] += amount
        repo = self.by_repo[repo_class(root.cwd)]
        repo["cost"] += amount
        if rollout.role is None:
            self.main_cost += amount
            repo["main_cost"] += amount
            return
        self.subagent_cost += amount
        repo["subagent_cost"] += amount
        session["subagent_cost"] += amount
        agent = self.agents[rollout.role]
        agent["cost"] += amount
        if unpriced_tokens:
            agent["unpriced_tokens"] += unpriced_tokens
        if rollout.thread not in self.agent_threads:
            agent["runs"] += 1
            self.agent_threads.add(rollout.thread)

    def add_validation(self, rollout):
        if rollout.thread in self.validated_threads:
            return
        self.validated_threads.add(rollout.thread)
        checked, drift = rollout.validation.get(self.day, (0, 0))
        self.validation.update(checked=checked, drift=drift)

    def skill_rows(self):
        by_skill, marginal = {}, {}
        for name in self.skills.keys() | self.skill_costs.keys():
            sessions = self.skill_sessions[name] | self.skill_costs[name].keys()
            costs = self.skill_costs[name]
            by_skill[name] = {
                "invocations": self.skills[name]["invocations"],
                "sessions": len(sessions),
                "cost": round(sum(costs.values()), 6),
                "by_repo_class": {},
            }
            groups = defaultdict(lambda: {
                "dedicated_sessions": 0, "mixed_sessions": 0,
                "dedicated_cost": 0.0, "mixed_cost_estimate": 0.0,
            })
            for thread in sessions:
                session = self.sessions[thread]
                half = session["repo_class"]
                attributed = costs.get(thread, 0)
                dedicated = len(session["skills"]) == 1 and attributed == session["cost"]
                kind = "dedicated" if dedicated else "mixed"
                groups[half][kind + "_sessions"] += 1
                groups[half]["dedicated_cost" if dedicated else "mixed_cost_estimate"] += attributed
                row = by_skill[name]["by_repo_class"].setdefault(half, Counter())
                row["sessions"] += 1
                row["invocations"] += session["skills"].get(name, 0)
                row["cost"] += attributed
            combined = {key: sum(row[key] for row in groups.values())
                        for key in next(iter(groups.values()))}
            marginal[name] = {**combined, "by_repo_class": dict(groups)}
        return by_skill, marginal

    def experiment_rows(self):
        rows = defaultdict(lambda: defaultdict(Counter))
        contaminated = Counter()
        for thread, markers in self.ab_markers.items():
            experiments = defaultdict(list)
            for (name, arm, _), override in markers.items():
                experiments[name].append((arm, override))
            for name, trials in experiments.items():
                arms = {arm for arm, _ in trials}
                if len(arms) != 1:
                    contaminated[name] += 1
                    continue
                arm = rows[name][arms.pop()]
                arm["trials"] += len(trials)
                arm["sessions"] += 1
                arm["overrides"] += sum(override for _, override in trials)
                arm["cost"] += self.sessions[thread]["cost"]
        return dict(rows), dict(contaminated)

    def payload(self, top_n):
        by_skill, marginal = self.skill_rows()
        experiments, contaminated = self.experiment_rows()
        total = self.main_cost + self.subagent_cost
        messages = sum(row["user_messages"] for row in self.sessions.values())
        status = "drift" if self.validation["drift"] else "ok"
        if not self.validation["checked"]:
            status = "unavailable"
        kpis = {
            "cost_per_day": total,
            "session_hours": sum(row["duration_hours"] for row in self.sessions.values()),
            "user_messages": messages,
            "interruptions": sum(row["interruptions"] for row in self.sessions.values()),
            "cost_per_user_message": ratio(total, messages),
        }
        return {
            "coverage": self.coverage,
            "validation": {"status": status, **self.validation},
            "message_coverage": "partial" if self.missing_messages else "complete",
            "skill_coverage": self.skill_coverage,
            "pricing_complete": not self.unpriced, "unpriced_tokens": dict(self.unpriced),
            "total": total, "main_cost": self.main_cost, "subagent_cost": self.subagent_cost,
            "session_count": len(self.sessions), "kpis": kpis,
            "compactions": sum(row["compactions"] for row in self.sessions.values()),
            "subagent_compactions": self.child_compactions,
            "cache_hit_rate": ratio(self.tokens["cached_input_tokens"], self.tokens["input_tokens"]),
            "reasoning_token_share": ratio(self.tokens["reasoning_output_tokens"],
                                           self.tokens["output_tokens"]),
            "tokens": {**self.tokens, "output": self.tokens["output_tokens"]},
            "by_model": dict(self.models), "by_family": dict(self.models),
            "responses_by_effort": dict(self.efforts),
            "by_subagent_type": dict(self.agents), "by_repo_class": dict(self.by_repo),
            "by_skill": by_skill, "by_skill_marginal": marginal,
            "ab_tests": experiments, "ab_tests_contaminated_sessions": contaminated,
            "top_sessions": sorted(self.sessions.values(), key=lambda row: -row["cost"])[:top_n],
        }
