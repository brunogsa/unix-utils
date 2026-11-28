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
isolated_subagent_runs = importlib.import_module("isolated_subagent_runs")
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


def wakeup(clock):
    """A turn the harness starts by itself: a user-type entry
    nobody typed."""
    record = typed(clock, "scheduled wakeup")
    record["isMeta"] = True
    return record


def spawns(clock, tool_use_id, prompt, output_tokens):
    """A main-session turn that dispatches one subagent."""
    return priced(clock, output_tokens, [{
        "type": "tool_use", "name": "Agent", "id": tool_use_id,
        "input": {
            "subagent_type": "general-purpose", "prompt": prompt}}])


def priced(clock, output_tokens, content=None):
    """An assistant turn billed at the haiku output rate, $5 per
    million tokens."""
    return {
        "type": "assistant",
        "timestamp": at(clock),
        "message": {
            "role": "assistant",
            "model": "claude-haiku-4-5",
            "content": content or [{"type": "text", "text": "ok"}],
            "usage": {"output_tokens": output_tokens}},
    }


def tool_turn(clock, name, tool_input):
    return {
        "type": "assistant",
        "timestamp": at(clock),
        "message": {
            "role": "assistant",
            "content": [{
                "type": "tool_use", "name": name,
                "id": f"toolu_{name}_{clock}", "input": tool_input}]},
    }


def runs_bash(clock, command):
    return tool_turn(clock, "Bash", {"command": command})


def asks(clock):
    return tool_turn(clock, "AskUserQuestion", {"questions": []})


def write_transcript(folder, records, name="session.jsonl"):
    path = Path(folder) / name
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records))
    return path


def write_subagent(folder, name, tool_use_id, records):
    """A subagent transcript with the sidecar that links it to
    the main session's dispatch."""
    path = write_transcript(folder, records, f"{name}.jsonl")
    (Path(folder) / f"{name}.meta.json").write_text(
        json.dumps({"toolUseId": tool_use_id}))
    return path


def implement_run_with_waits(third_wakeup):
    """An implement run of 229 minutes: 17 typed, 212 harness.

    Its watch-pr run holds three 45-minute waits and three
    2-minute checks."""
    return [
        typed("12:00:00", "/implement"),
        said("12:20:00", "task one built"),
        typed("12:32:00", "looks good, carry on"),
        invokes("12:52:00", QUALITY_GATE),
        said("13:00:00", "gate running"),
        typed("13:03:00", "go on"),
        done("13:17:00", QUALITY_GATE),
        invokes("13:17:00", ADDRESS_VERDICTS),
        said("13:20:00", "verdicts applied"),
        typed("13:22:00", "fine"),
        done("13:28:00", ADDRESS_VERDICTS),
        invokes("13:28:00", WATCH_PR),
        wakeup("14:13:00"),
        said("14:15:00", "check one: CI pending"),
        wakeup("15:00:00"),
        said("15:02:00", "check two: CI pending"),
        third_wakeup,
        done("15:49:00", WATCH_PR),
        done("15:49:00", IMPLEMENT),
    ]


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

    def test_should_split_its_harness_and_developer_minutes_by_nested_run_with_watch_prs_waits_on_their_own_line_when_the_report_shows_a_group_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_skill_caps(Path(tmp) / "skills", {
                WATCH_PR: {
                    "cap-harness-minutes": 140,
                    "cap-harness-minutes-runs": 20},
            })
            caps = report._read_report_caps(
                skill_caps.collect_caps([Path(tmp) / "skills"]))
            transcript = write_transcript(
                tmp, implement_run_with_waits(
                    wakeup("15:47:00")))
            group = group_runs.read_group_run(
                transcript, IMPLEMENT, NESTED_SKILLS)
            lines = group_runs.minute_split_lines(transcript, group)
            own, nested = group_runs.measure_group_run(transcript, group)
            breaches = group_runs.group_breach_lines(
                own, nested, caps, PR_LABEL)
        self.assertEqual(lines, [
            "implement own work: developer minutes 12, harness minutes 40",
            "quality-gate: developer minutes 3, harness minutes 22",
            "address-verdicts: developer minutes 2, harness minutes 9",
            "watch-pr: developer minutes 0, harness minutes 6",
            "watch-pr waits: developer minutes 0, harness minutes 135",
            "total: developer minutes 17, harness minutes 212",
        ])
        self.assertEqual(breaches, [
            f"BREACH {PR_LABEL}: watch-pr harness minutes 141"
            " exceeds cap 140"])

    def test_should_round_each_split_line_and_the_total_up_on_their_own(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = write_transcript(tmp, [
                typed("12:00:00", "/implement"),
                invokes("12:10:24", QUALITY_GATE),
                done("12:20:48", QUALITY_GATE),
                invokes("12:20:48", ADDRESS_VERDICTS),
                done("12:31:12", ADDRESS_VERDICTS),
                done("12:31:12", IMPLEMENT),
            ])
            group = group_runs.read_group_run(
                transcript, IMPLEMENT, NESTED_SKILLS)
            lines = group_runs.minute_split_lines(transcript, group)
            unrounded = group_runs.minute_split(transcript, group)
        self.assertEqual(lines[:3], [
            "implement own work: developer minutes 0, harness minutes 11",
            "quality-gate: developer minutes 0, harness minutes 11",
            "address-verdicts: developer minutes 0, harness minutes 11",
        ])
        self.assertEqual(
            lines[-1], "total: developer minutes 0, harness minutes 32")
        for line in unrounded[:3]:
            self.assertAlmostEqual(line.harness, 10.4)
        self.assertAlmostEqual(unrounded[-1].harness, 31.2)

    def test_should_leave_a_typed_looking_wakeup_out_of_the_waits_line_and_the_harness_minutes(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_skill_caps(Path(tmp) / "skills", {
                WATCH_PR: {
                    "cap-harness-minutes": 95,
                    "cap-harness-minutes-runs": 20},
            })
            caps = report._read_report_caps(
                skill_caps.collect_caps([Path(tmp) / "skills"]))
            transcript = write_transcript(
                tmp, implement_run_with_waits(
                    typed("15:47:00", "check the PR")))
            group = group_runs.read_group_run(
                transcript, IMPLEMENT, NESTED_SKILLS)
            lines = group_runs.minute_split_lines(transcript, group)
            own, nested = group_runs.measure_group_run(transcript, group)
            breaches = group_runs.group_breach_lines(
                own, nested, caps, PR_LABEL)
        self.assertEqual(lines, [
            "implement own work: developer minutes 12, harness minutes 40",
            "quality-gate: developer minutes 3, harness minutes 22",
            "address-verdicts: developer minutes 2, harness minutes 9",
            "watch-pr: developer minutes 0, harness minutes 6",
            "watch-pr waits: developer minutes 0, harness minutes 90",
            "total: developer minutes 17, harness minutes 167",
        ])
        self.assertEqual(breaches, [
            f"BREACH {PR_LABEL}: watch-pr harness minutes 96"
            " exceeds cap 95"])

    def test_should_end_the_run_at_that_marker_and_a_run_without_one_should_read_no_done_marker_when_an_s4_skill_run_emits_its_skills_own_new_done_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            planned = write_transcript(tmp, [
                typed("11:00:00", "/to-plan"),
                said("11:12:00", "plan drafted"),
                done("11:20:05", "to-plan"),
            ], "planned.jsonl")
            unfinished = write_transcript(tmp, [
                typed("09:00:00", "/brainstorm-why"),
                said("09:30:00", "still asking questions"),
            ], "unfinished.jsonl")
            ended = group_runs.run_end_line(planned, "to-plan")
            unmarked = group_runs.run_end_line(
                unfinished, "brainstorm-why")
        self.assertEqual(ended, "to-plan: ended 11:20:05 UTC")
        self.assertEqual(unmarked, "brainstorm-why: no done marker")

    def test_should_be_its_own_isolated_subagent_run_with_its_money_reported_apart_when_address_verdicts_or_address_ai_comments_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = write_transcript(tmp, [
                typed("10:00:00", "/address-verdicts"),
                spawns("10:00:05", "toolu_av",
                       "Run /address-verdicts on this branch", 5000),
                typed("10:30:00", "/address-ai-comments"),
                spawns("10:30:05", "toolu_aic",
                       "Run /address-ai-comments on this PR", 5000),
            ])
            subagents = [
                write_subagent(tmp, "agent-av", "toolu_av", [
                    priced("10:00:10", 280000)]),
                write_subagent(tmp, "agent-aic", "toolu_aic", [
                    priced("10:30:10", 180000)]),
            ]
            runs = isolated_subagent_runs.isolated_runs(main, subagents)
            main_money = group_runs.transcript_money(main)
        self.assertEqual(
            [(run.skill, round(run.money_usd, 2), run.inline)
             for run in runs],
            [("address-verdicts", 1.40, False),
             ("address-ai-comments", 0.90, False)])
        self.assertAlmostEqual(main_money, 0.05)

    def test_should_record_it_as_its_own_run_and_subtract_its_minutes_and_money_from_the_group_run_if_the_developer_invokes_a_skill_while_a_group_run_is_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = write_transcript(tmp, [
                typed("12:00:00", "/implement"),
                priced("12:05:00", 100000),
                typed("12:08:00", "go on"),
                invokes("12:20:00", "to-spec"),
                priced("12:25:00", 640000),
                typed("12:35:00", "the answer to question one"),
                said("12:36:00", "question two"),
                typed("12:51:00", "the answer to question two"),
                done("12:55:00", "to-spec"),
                done("13:00:00", IMPLEMENT),
            ])
            group = group_runs.read_group_run(transcript, IMPLEMENT, ())
            own, typed_run = group_runs.split_typed_run(
                transcript, group, "to-spec")
        self.assertEqual(typed_run.skill, "to-spec")
        self.assertEqual(typed_run.developer_minutes, 25)
        self.assertAlmostEqual(typed_run.money_usd, 3.20)
        self.assertEqual(own.skill, IMPLEMENT)
        self.assertEqual(own.developer_minutes, 3)
        self.assertAlmostEqual(own.money_usd, 0.50)

    def test_should_end_it_at_the_agent_judged_final_turn_and_flag_it_no_done_marker_if_an_s4_skill_run_has_no_done_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            interrupted = write_transcript(tmp, [
                typed("10:00:00", "/address-ai-comments"),
                said("10:12:00", "first AI! task applied"),
                said("10:40:00", "second AI! task applied"),
            ])
            finished = write_transcript(tmp, [
                typed("11:00:00", "/to-plan"),
                done("11:20:05", "to-plan"),
            ], "finished.jsonl")
            line = group_runs.judged_end_line(
                interrupted, "address-ai-comments")
            finished_line = group_runs.judged_end_line(
                finished, "to-plan")
        self.assertEqual(
            line,
            "address-ai-comments: no done marker,"
            " ended 10:40:00 UTC at its final turn")
        self.assertEqual(finished_line, "to-plan: ended 11:20:05 UTC")

    def test_should_make_replies_and_exchanges_with_the_developer_run_in_main_when_address_verdicts_or_address_ai_comments_runs_isolated_in_a_subagent_its_commits_pushes(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = write_transcript(tmp, [
                typed("10:00:00", "/address-verdicts"),
                spawns("10:00:05", "toolu_av",
                       "Run /address-verdicts on this branch", 5000),
                asks("10:15:00"),
                runs_bash("10:20:00", "git commit -q -m 'apply two'"),
                typed("10:30:00", "/address-ai-comments"),
                spawns("10:30:05", "toolu_aic",
                       "Run /address-ai-comments on this PR", 5000),
                runs_bash("10:50:00", "git push"),
            ])
            subagents = [
                write_subagent(tmp, "agent-av", "toolu_av", [
                    priced("10:00:10", 1000)]),
                write_subagent(tmp, "agent-aic", "toolu_aic", [
                    priced("10:30:10", 1000),
                    runs_bash("10:31:00", "git commit -q -m 'oops'")]),
            ]
            owners = isolated_subagent_runs.isolated_action_owners(
                main, subagents)
        self.assertEqual(
            [(run.skill, run.in_main, run.in_subagent)
             for run in owners],
            [("address-verdicts", 2, 0),
             ("address-ai-comments", 1, 1)])

    def test_should_charge_a_watch_pr_check_inside_the_typed_run_to_watch_pr_and_not_to_the_typed_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = write_transcript(tmp, [
                typed("09:00:00", "/implement"),
                invokes("09:50:00", WATCH_PR),
                said("10:00:00", "waiting for the next check"),
                typed("10:20:00", "/to-spec"),
                invokes("10:20:05", "to-spec"),
                said("10:30:00", "drafting"),
                wakeup("10:45:00"),
                said("10:47:00", "check: CI pending"),
                said("10:50:00", "drafting again"),
                done("10:55:00", "to-spec"),
                done("10:56:00", WATCH_PR),
                done("11:00:00", IMPLEMENT),
            ])
            group = group_runs.read_group_run(
                transcript, IMPLEMENT, (WATCH_PR,))
            own, typed_run = group_runs.split_typed_run(
                transcript, group, "to-spec")
        self.assertAlmostEqual(
            typed_run.harness_minutes, 34 + 55 / 60 - 2)
        self.assertAlmostEqual(
            own.harness_minutes, 100 - (34 + 55 / 60 - 2))

    def test_should_leave_the_group_run_unsplit_and_return_no_typed_run_when_the_developer_typed_skill_never_wrote_its_done_marker_inside_the_group_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = write_transcript(tmp, [
                typed("12:00:00", "/implement"),
                priced("12:05:00", 100000),
                typed("12:08:00", "go on"),
                invokes("12:20:00", "to-spec"),
                priced("12:25:00", 640000),
                done("13:00:00", IMPLEMENT),
            ])
            group = group_runs.read_group_run(transcript, IMPLEMENT, ())
            own, typed_run = group_runs.split_typed_run(
                transcript, group, "to-spec")
        self.assertIsNone(typed_run)
        self.assertEqual(own.skill, IMPLEMENT)
        self.assertEqual(own.developer_minutes, 3)
        self.assertAlmostEqual(own.money_usd, 3.70)

    def test_should_end_a_group_run_with_no_done_marker_at_its_final_turn_and_still_measure_and_split_its_minutes(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = write_transcript(tmp, [
                typed("12:00:00", "/implement"),
                said("12:10:00", "building the first task"),
                typed("12:12:00", "go on"),
                said("12:40:00", "second task applied"),
            ])
            group = group_runs.read_group_run(
                transcript, IMPLEMENT, NESTED_SKILLS)
            own, nested = group_runs.measure_group_run(transcript, group)
            lines = group_runs.minute_split_lines(transcript, group)
        self.assertFalse(group.done_marker_found)
        self.assertEqual(group.end, parse_ts(at("12:40:00")))
        self.assertEqual(nested, [])
        self.assertEqual(own.developer_minutes, 2)
        self.assertEqual(own.harness_minutes, 38)
        self.assertEqual(lines[-1], (
            "total: developer minutes 2, harness minutes 38"))

    def test_should_show_a_group_runs_money_as_unavailable_and_check_no_cap_against_a_partial_sum_when_one_nested_agents_money_is_unknown(self):
        own = money_run("to-spec", 4.10)
        known = money_run("spec-writer", 1.25)
        unknown = money_run("spec-reviewer", None)
        caps = {"to-spec": {"money_usd": 5}}
        inclusive = group_runs.inclusive_run(own, [known, unknown])
        lines = group_runs.group_breach_lines(
            own, [known, unknown], caps, PR_LABEL)
        self.assertIsNone(inclusive.money_usd)
        self.assertEqual(lines, [])
        self.assertAlmostEqual(
            group_runs.inclusive_run(own, [known]).money_usd, 5.35)


if __name__ == "__main__":
    unittest.main(verbosity=2)
