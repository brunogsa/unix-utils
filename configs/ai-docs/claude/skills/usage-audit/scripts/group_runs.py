"""Group runs read over their inclusive span."""

import importlib
import sys
from collections import namedtuple
from pathlib import Path

# review_measures_report is a sibling script, so put its
# folder on sys.path before importing it.
sys.path.insert(0, str(Path(__file__).resolve().parent))

review_runs = importlib.import_module("review_runs")
report = importlib.import_module("review_measures_report")
core = importlib.import_module("usage_report_core")

# Skills whose run holds other skills' runs inside it.
GROUP_SKILLS = (
    "implement", "address-pr-comments", "watch-pr", "to-spec", "to-plan")

GroupRun = namedtuple(
    "GroupRun", "skill start end done_marker_found nested")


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
    marker has no end and no nested runs."""
    run = review_runs.find_run(path, skill)
    if not run.done_marker_found:
        return GroupRun(skill, run.start, None, False, [])
    found = [nested_run(path, name, run) for name in nested_skills]
    nested = sorted(
        (found_run for found_run in found if found_run),
        key=lambda found_run: found_run.start)
    return GroupRun(skill, run.start, run.end, True, nested)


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


def inclusive_run(own, nested):
    """The group run with its nested runs' money added back.

    The money reader gives each nested run's money to that run
    alone, and minutes need no such step."""
    parts = [run.money_usd for run in (own, *nested)]
    if any(part is None for part in parts):
        return own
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
