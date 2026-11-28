"""Group runs read over their inclusive span."""

import importlib
import re
import sys
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path

# review_measures_report is a sibling script, so put its
# folder on sys.path before importing it.
sys.path.insert(0, str(Path(__file__).resolve().parent))

review_runs = importlib.import_module("review_runs")
report = importlib.import_module("review_measures_report")
core = importlib.import_module("usage_report_core")
scan = importlib.import_module("usage_report_scan")

# Skills that run in their own subagent, away from main.
ISOLATED_SKILLS = ("address-verdicts", "address-ai-comments")

# Skills whose run holds other skills' runs inside it.
GROUP_SKILLS = (
    "implement", "address-pr-comments", "watch-pr", "to-spec", "to-plan")

GroupRun = namedtuple(
    "GroupRun", "skill start end done_marker_found nested")


def run_end_line(path, skill):
    """Where the run of skill ended: at its own done marker, or
    "no done marker" when the transcript holds none."""
    run = review_runs.find_run(path, skill)
    if not run.done_marker_found:
        return f"{skill}: no done marker"
    ended = datetime.fromtimestamp(run.end, timezone.utc)
    return f"{skill}: ended {ended:%H:%M:%S} UTC"


def final_turn_epoch(path, start):
    """The epoch of the last assistant turn from start on."""
    epochs = [
        core.parse_ts(record.get("timestamp"))
        for record in core.iter_records(path)
        if record.get("type") == "assistant"]
    return max((epoch for epoch in epochs
                if epoch is not None and epoch >= start), default=start)


def judged_end_line(path, skill):
    """run_end_line, and for a run with no done marker also the
    final turn it ended at."""
    line = run_end_line(path, skill)
    run = review_runs.find_run(path, skill)
    if run.done_marker_found:
        return line
    ended = datetime.fromtimestamp(
        final_turn_epoch(path, run.start), timezone.utc)
    return f"{line}, ended {ended:%H:%M:%S} UTC at its final turn"


def invokes_skill(content, skill):
    """True when an assistant record calls the Skill tool for
    skill."""
    if not isinstance(content, list):
        return False
    return any(
        isinstance(block, dict) and block.get("type") == "tool_use"
        and block.get("name") == "Skill"
        and (block.get("input") or {}).get("skill") == skill
        for block in content)


def nested_run(path, skill, group):
    """The run of skill inside the group run's span: it starts
    at the record that invokes it and ends at its own done
    marker. None when it never ended inside the span."""
    marker = review_runs.done_marker_pattern(skill)
    start = None
    for record in core.iter_records(path):
        epoch = core.parse_ts(record.get("timestamp"))
        if epoch is None or not group.start <= epoch <= group.end:
            continue
        content = (record.get("message") or {}).get("content")
        if start is None:
            if invokes_skill(content, skill):
                start = epoch
        elif any(marker.search(text)
                 for text in core.iter_text_payloads(content)):
            return review_runs.Run(start, epoch, True, epoch, skill)
    return None


def read_group_run(path, skill, nested_skills):
    """The group run of skill: it ends at its own done marker,
    whatever nested runs ended before it. A run with no done
    marker ends at its final turn, flagged by
    done_marker_found False."""
    run = review_runs.find_run(path, skill)
    end = run.end if run.done_marker_found else final_turn_epoch(
        path, run.start)
    span = run._replace(end=end)
    found = [nested_run(path, name, span) for name in nested_skills]
    nested = sorted(
        (found_run for found_run in found if found_run),
        key=lambda found_run: found_run.start)
    return GroupRun(
        skill, run.start, end, run.done_marker_found, nested)


def skill_run(path, run):
    """The measures of one run over its own start and end."""
    minutes = review_runs.run_minutes(path, run.start, run.end)
    return report.SkillRun(
        skill=run.skill,
        developer_minutes=minutes.developer,
        harness_minutes=minutes.harness,
        money_usd=None)


def measure_group_run(path, group):
    """The group run's measures, then each nested run's.

    Minutes of the group run span the wall clock from its start
    to its end, so they hold the nested runs already."""
    return (skill_run(path, group),
            [skill_run(path, run) for run in group.nested])


def wakeup_check_minutes(path, run):
    """Minutes of the checks the harness starts by itself inside
    run: from each wakeup turn to the record after it."""
    epochs = []
    for record in review_runs.records_once(path):
        epoch = review_runs.conversation_epoch(
            record, run.start, run.end)
        if epoch is None or record.get("type") not in (
                "user", "assistant"):
            continue
        content = (record.get("message") or {}).get("content")
        epochs.append((
            epoch, record.get("type") == "user"
            and starts_by_itself(record, content)))
    seconds = sum(
        following - epoch
        for (epoch, is_wakeup), (following, _) in zip(
            epochs, epochs[1:])
        if is_wakeup)
    return seconds / review_runs.SECONDS_PER_MINUTE


def split_typed_run(path, group, skill):
    """The group run's measures without the skill run the
    developer typed inside it, then that run's own measures.

    A watch-pr check that fires inside the typed run stays with
    the group run: its minutes leave the typed run.

    A typed run with no done marker inside the group run
    cannot be split out: the group run comes back whole, with
    its own money, and the typed run is None."""
    typed_run = nested_run(path, skill, group)
    whole = skill_run(path, group)
    if typed_run is None:
        return whole._replace(money_usd=transcript_money(
            path, group.start, group.end + 1)), None
    typed_measures = skill_run(path, typed_run)
    typed_measures = typed_measures._replace(
        harness_minutes=typed_measures.harness_minutes
        - wakeup_check_minutes(path, typed_run),
        money_usd=transcript_money(
            path, typed_run.start, typed_run.end + 1))
    group_money = transcript_money(path, group.start, group.end + 1)
    return whole._replace(
        developer_minutes=(
            whole.developer_minutes - typed_measures.developer_minutes),
        harness_minutes=(
            whole.harness_minutes - typed_measures.harness_minutes),
        money_usd=group_money - typed_measures.money_usd,
    ), typed_measures


MinuteLine = namedtuple("MinuteLine", "label developer harness")


def starts_by_itself(record, content):
    """True when a record opens a turn nobody typed: an
    assistant turn, or a user entry that is no typed message
    and no tool result."""
    if record.get("type") == "assistant":
        return True
    return (record.get("type") == "user"
            and not core.is_human_message(record, content)
            and not review_runs.tool_block_ids(
                content, "tool_result", "tool_use_id"))


def wait_spans(path, start, end):
    """The (start, end) of each wait inside [start, end]: a gap
    longer than the idle limit that ends in a turn nobody typed.

    A wakeup logged as a typed message ends a gap instead, and
    the minutes code leaves that gap out of the harness
    minutes."""
    idle_limit = (review_runs.IDLE_GAP_MINUTES
                  * review_runs.SECONDS_PER_MINUTE)
    spans = []
    previous = None
    for record in review_runs.records_once(path):
        epoch = review_runs.conversation_epoch(record, start, end)
        if epoch is None or record.get("type") not in ("user", "assistant"):
            continue
        content = (record.get("message") or {}).get("content")
        if (previous is not None and epoch - previous > idle_limit
                and starts_by_itself(record, content)):
            spans.append((previous, epoch))
        previous = epoch
    return spans


def waits_minutes(spans, run=None):
    """Minutes of the waits inside run, or of every wait when no
    run is given."""
    return sum(
        (end - start) / review_runs.SECONDS_PER_MINUTE
        for start, end in spans
        if run is None or run.start <= start and end <= run.end)


def minute_split(path, group):
    """The group run's minutes by run: its own work, each nested
    run, watch-pr's waits on a line of their own, then the
    total.

    A wait leaves the run that holds it, so the lines sum to the
    total."""
    own, nested = measure_group_run(path, group)
    spans = wait_spans(path, group.start, group.end)
    in_nested = sum(waits_minutes(spans, run) for run in group.nested)
    own_work = MinuteLine(
        f"{group.skill} own work",
        own.developer_minutes - sum(
            run.developer_minutes for run in nested),
        own.harness_minutes - sum(run.harness_minutes for run in nested)
        - (waits_minutes(spans) - in_nested))
    nested_lines = [
        MinuteLine(
            measured.skill, measured.developer_minutes,
            measured.harness_minutes - waits_minutes(spans, run))
        for run, measured in zip(group.nested, nested)]
    return [
        own_work, *nested_lines,
        MinuteLine("watch-pr waits", 0, waits_minutes(spans)),
        MinuteLine("total", own.developer_minutes, own.harness_minutes)]


def minute_split_lines(path, group):
    """The split as report lines, each minute count rounded up
    on its own."""
    return [
        f"{line.label}: developer minutes"
        f" {report.shown_value('developer_minutes', line.developer)},"
        " harness minutes"
        f" {report.shown_value('harness_minutes', line.harness)}"
        for line in minute_split(path, group)]


IsolatedRun = namedtuple("IsolatedRun", "skill money_usd inline")


def transcript_money(path, since=0, until=float("inf")):
    """The money of one transcript alone, subagents left out,
    over [since, until)."""
    return scan.scan_transcript(path, since, until, set())["cost"]


def spawned_skill(prompt):
    """The isolated skill a dispatch prompt runs, or None."""
    return next(
        (skill for skill in ISOLATED_SKILLS if f"/{skill}" in prompt),
        None)


def linked_isolated_skills(main_path, subagent_paths):
    """(subagent path, dispatch tool_use id, skill) of each
    subagent that runs an isolated skill.

    A subagent links to its dispatch by the toolUseId in its
    sidecar."""
    dispatched = {
        tool_use_id: prompt
        for _, prompt, _, tool_use_id in scan.collect_agent_spawns(
            [main_path])[main_path]}
    linked = []
    for subagent_path in subagent_paths:
        meta = scan.read_sidecar(str(subagent_path)) or {}
        tool_use_id = meta.get("toolUseId")
        skill = spawned_skill(dispatched.get(tool_use_id, ""))
        if skill:
            linked.append((subagent_path, tool_use_id, skill))
    return linked


def isolated_runs(main_path, subagent_paths):
    """The isolated skill runs of a session, each with the
    money of its own subagent transcript.

    Its money stays out of the main transcript's, which
    transcript_money reads alone."""
    return [
        IsolatedRun(skill, transcript_money(subagent_path), False)
        for subagent_path, _, skill in linked_isolated_skills(
            main_path, subagent_paths)]


IsolatedActions = namedtuple("IsolatedActions", "skill in_main in_subagent")

# A Bash command that commits, pushes or replies on a PR.
DEVELOPER_FACING_COMMAND = re.compile(
    r"\bgit (commit|push)\b|\bgh pr comment\b|/replies\b")


def tool_uses(path):
    """The (epoch, tool_use block) of every tool call in a
    transcript."""
    for record in core.iter_records(path):
        epoch = core.parse_ts(record.get("timestamp"))
        content = (record.get("message") or {}).get("content")
        if epoch is None or not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get(
                    "type") == "tool_use":
                yield epoch, block


def is_developer_facing(block):
    """True when a tool call commits, pushes, replies or asks
    the developer a question."""
    if block.get("name") == "AskUserQuestion":
        return True
    command = (block.get("input") or {}).get("command", "")
    return (block.get("name") == "Bash"
            and bool(DEVELOPER_FACING_COMMAND.search(command)))


def action_epochs(path):
    """The epoch of each commit, push, reply or question to the
    developer that a transcript makes."""
    return [epoch for epoch, block in tool_uses(path)
            if is_developer_facing(block)]


def dispatch_epochs(main_path):
    """The epoch of each Agent dispatch, by its tool_use id."""
    return {block.get("id"): epoch
            for epoch, block in tool_uses(main_path)
            if block.get("name") == "Agent"}


def isolated_action_owners(main_path, subagent_paths):
    """For each isolated run, the commits, pushes, replies and
    questions made in main from its dispatch to the next
    dispatch, and those made inside its subagent.

    The first count holds them all and the second stays 0."""
    linked = linked_isolated_skills(main_path, subagent_paths)
    dispatched = dispatch_epochs(main_path)
    starts = sorted(dispatched[tool_use_id] for _, tool_use_id, _ in linked)
    main_actions = action_epochs(main_path)
    owners = []
    for subagent_path, tool_use_id, skill in linked:
        start = dispatched[tool_use_id]
        end = next((later for later in starts if later > start),
                   float("inf"))
        owners.append(IsolatedActions(
            skill,
            sum(1 for epoch in main_actions if start <= epoch < end),
            len(action_epochs(subagent_path))))
    return owners


def inclusive_run(own, nested):
    """The group run with its nested runs' money added back.

    The money reader gives each nested run's money to that run
    alone, and minutes need no such step. When any part is
    unknown the group's money is unknown too, never the partial
    sum, so no cap is checked against it."""
    parts = [run.money_usd for run in (own, *nested)]
    if any(part is None for part in parts):
        return own._replace(money_usd=None)
    money = round(sum(parts), report.FLOAT_NOISE_DIGITS)
    return own._replace(money_usd=money)


def only_measure(run, field):
    """The run with every capped measure but field left out."""
    return run._replace(**{
        other: None for other, _, _, _ in report.CAPPED_MEASURES
        if other != field})


def nested_parts_text(nested, field, label, value_format):
    values = [(run.skill, getattr(run, field)) for run in nested
              if getattr(run, field) is not None]
    parts = ", ".join(
        f"{skill} {value_format.format(report.shown_value(field, value))}"
        for skill, value in values)
    return f" (nested {label}: {parts})" if parts else ""


def group_breach_lines(own, nested, caps, label):
    """Breach lines for the group run over its inclusive
    measures, each listing the nested parts of that measure,
    then the lines of each nested run against its own caps."""
    inclusive = inclusive_run(own, nested)
    lines = []
    for field, measure_label, value_format, _ in report.CAPPED_MEASURES:
        suffix = nested_parts_text(
            nested, field, measure_label, value_format)
        lines += [
            line + suffix for line in report._breach_lines(
                [only_measure(inclusive, field)], caps, label)]
    return lines + report._breach_lines(nested, caps, label)
