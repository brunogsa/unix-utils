#!/usr/bin/env python3
"""Tests for group_runs.py - a group skill's run read over its
inclusive span, nested runs included.

Fixtures: synthetic transcript JSONL files and skill folders
written into tempfile directories; nothing here reads
~/.claude.

Usage:
  python3 scripts/tests/test_group_runs.py
"""

import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

group_runs = importlib.import_module("group_runs")
report = importlib.import_module("review_measures_report")
skill_caps = importlib.import_module("skill_caps")
parse_ts = importlib.import_module("usage_report_core").parse_ts

DAY = "2026-11-20"
IMPLEMENT = "implement"
QUALITY_GATE = "quality-gate"
ADDRESS_VERDICTS = "address-verdicts"
WATCH_PR = "watch-pr"
NESTED_SKILLS = (QUALITY_GATE, ADDRESS_VERDICTS, WATCH_PR)
PR_LABEL = "https://example.test/acme/shop/pull/7"


def at(clock):
    return f"{DAY}T{clock}Z"


def typed(clock, text):
    return {
        "type": "user",
        "timestamp": at(clock),
        "message": {
            "role": "user",
            "content": [{"type": "text", "text": text}]},
    }


def said(clock, text):
    return {
        "type": "assistant",
        "timestamp": at(clock),
        "message": {
            "role": "assistant",
            "content": [{"type": "text", "text": text}]},
    }


def invokes(clock, skill):
    return {
        "type": "assistant",
        "timestamp": at(clock),
        "message": {
            "role": "assistant",
            "content": [{
                "type": "tool_use", "name": "Skill",
                "id": f"toolu_{skill}",
                "input": {"skill": skill}}]},
    }


def done(clock, skill):
    return said(clock, f"report\n<!-- claude-done: {skill} -->")


def money_run(skill, money_usd):
    return report.SkillRun(
        skill=skill, developer_minutes=None, harness_minutes=None,
        money_usd=money_usd)


def write_transcript(folder, records):
    path = Path(folder) / "session.jsonl"
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records))
    return path


def write_skill_caps(root, caps_by_skill):
    for skill, declared in caps_by_skill.items():
        skill_file = Path(root) / skill / "SKILL.md"
        skill_file.parent.mkdir(parents=True)
        lines = [f"{key}: {value}" for key, value in declared.items()]
        skill_file.write_text("\n".join(["---", *lines, "---", ""]))


class TestGroupRuns(unittest.TestCase):

    def test_counts_nested_minutes_in_implements_measures_and_checks_each_nested_run_against_its_own_caps(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_skill_caps(Path(tmp) / "skills", {
                IMPLEMENT: {
                    "cap-harness-minutes": 95,
                    "cap-harness-minutes-runs": 20},
                QUALITY_GATE: {
                    "cap-harness-minutes": 35,
                    "cap-harness-minutes-runs": 20},
            })
            caps = report._read_report_caps(
                skill_caps.collect_caps([Path(tmp) / "skills"]))
            transcript = write_transcript(tmp, [
                typed("12:00:00", "/implement"),
                said("12:10:00", "building the first task"),
                invokes("12:30:00", QUALITY_GATE),
                done("13:06:00", QUALITY_GATE),
                invokes("13:10:00", ADDRESS_VERDICTS),
                done("13:14:00", ADDRESS_VERDICTS),
                done("13:36:00", IMPLEMENT),
            ])
            group = group_runs.read_group_run(
                transcript, IMPLEMENT, NESTED_SKILLS)
            own, nested = group_runs.measure_group_run(transcript, group)
            lines = group_runs.group_breach_lines(
                own, nested, caps, PR_LABEL)
        self.assertEqual(lines, [
            f"BREACH {PR_LABEL}: implement harness minutes 96"
            " exceeds cap 95 (nested harness minutes:"
            " quality-gate 36, address-verdicts 4)",
            f"BREACH {PR_LABEL}: quality-gate harness minutes 36"
            " exceeds cap 35",
        ])

    def test_ends_implement_at_its_own_marker_not_at_the_nested_quality_gate_marker_when_it_emits_it_after_the_pr_refresh_and_the_ci_watch(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = write_transcript(tmp, [
                typed("13:40:00", "/implement"),
                invokes("14:00:00", QUALITY_GATE),
                done("14:31:40", QUALITY_GATE),
                said("14:40:00", "PR description refreshed"),
                invokes("14:45:00", WATCH_PR),
                done("14:50:00", WATCH_PR),
                done("14:52:07", IMPLEMENT),
            ])
            group = group_runs.read_group_run(
                transcript, IMPLEMENT, NESTED_SKILLS)
        nested_ends = {run.skill: run.end for run in group.nested}
        self.assertEqual(group.end, parse_ts(at("14:52:07")))
        self.assertEqual(
            nested_ends[QUALITY_GATE], parse_ts(at("14:31:40")))

    def test_compares_the_inclusive_cost_against_the_cap_not_the_cost_of_the_groups_own_span(self):
        own = money_run(IMPLEMENT, 9.40)
        nested = [
            money_run(QUALITY_GATE, 3.00),
            money_run(ADDRESS_VERDICTS, 2.10),
        ]
        caps = {IMPLEMENT: {"money_usd": 14}}
        lines = group_runs.group_breach_lines(
            own, nested, caps, PR_LABEL)
        self.assertEqual(lines, [
            f"BREACH {PR_LABEL}: implement money 14.5 exceeds cap 14"
            " (nested money: quality-gate $3.00,"
            " address-verdicts $2.10)",
        ])


if __name__ == "__main__":
    unittest.main(verbosity=2)
