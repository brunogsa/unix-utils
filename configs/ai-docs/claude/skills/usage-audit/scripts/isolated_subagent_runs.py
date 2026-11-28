"""Skill runs that execute in their own subagent, away from
main: their money and their commits, pushes, replies and
questions."""

import importlib
import re
import sys
from collections import namedtuple
from pathlib import Path

# group_runs is a sibling script, so put its folder on
# sys.path before importing it.
sys.path.insert(0, str(Path(__file__).resolve().parent))

group_runs = importlib.import_module("group_runs")
core = importlib.import_module("usage_report_core")
scan = importlib.import_module("usage_report_scan")

# Skills that run in their own subagent, away from main.
ISOLATED_SKILLS = ("address-verdicts", "address-ai-comments")

IsolatedRun = namedtuple("IsolatedRun", "skill money_usd inline")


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
    group_runs.transcript_money reads alone."""
    return [
        IsolatedRun(
            skill, group_runs.transcript_money(subagent_path), False)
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
    """For each isolated run, two counts of commits, pushes,
    replies and questions: those made in main from its dispatch
    to the next isolated run's dispatch, and those made inside
    its own subagent."""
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
