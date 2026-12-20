#!/usr/bin/env python3
"""Tests for code_writing_inputs.py and code-writing-report.py:
the code that builds the code-writing report's inputs from
transcripts and the counts file, and the CLI that prints it.

Fixtures: synthetic transcript JSONL files, counts files and
caps folders written into tempfile directories; nothing here
reads ~/.claude, GitHub or the clock.
"""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

load_script = __import__("script_loader").load_script

sys.path.insert(0, str(Path(__file__).parent.parent))

inputs = load_script("code_writing_inputs", "code_writing_inputs.py")
cli = load_script("code_writing_report_cli", "code-writing-report.py")
report = load_script("code_writing_report", "code_writing_report.py")

DAY = "2026-11-20"
PR_COMMENTS = "address-pr-comments"
IMPLEMENT = "implement"
ADDRESS_VERDICTS = "address-verdicts"
HAIKU_MILLION_OUTPUT_USD = 5.0


def at(clock):
    return f"{DAY}T{clock}Z"


def typed(clock, text):
    return {
        "type": "user", "timestamp": at(clock),
        "message": {
            "role": "user",
            "content": [{"type": "text", "text": text}]}}


def said(clock, text):
    return {
        "type": "assistant", "timestamp": at(clock),
        "message": {
            "role": "assistant",
            "content": [{"type": "text", "text": text}]}}


def priced(clock):
    """A turn billed at the haiku output rate: one million
    output tokens, $5."""
    return {
        "type": "assistant", "timestamp": at(clock),
        "message": {
            "role": "assistant", "model": "claude-haiku-4-5",
            "content": [{"type": "text", "text": "ok"}],
            "usage": {"output_tokens": 1_000_000}}}


def invokes(clock, skill):
    return {
        "type": "assistant", "timestamp": at(clock),
        "message": {
            "role": "assistant",
            "content": [{
                "type": "tool_use", "name": "Skill",
                "id": f"toolu_{skill}",
                "input": {"skill": skill, "args": "--auto"}}]}}


def done(clock, skill):
    return said(clock, f"report\n<!-- claude-done: {skill} -->")


def write_transcript(folder, name, records):
    path = Path(folder) / f"{name}.jsonl"
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records))
    return path


def pr_comments_records():
    return [
        typed("10:00:00", f"/{PR_COMMENTS} --auto"),
        priced("10:01:00"),
        done("10:05:00", PR_COMMENTS),
    ]


class BuildInputsTest(unittest.TestCase):

    def build(self, records, counts):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_transcript(tmp, "session", records)
            return inputs.build_inputs([path], counts)

    def test_should_build_one_code_run_with_its_mode_money_and_minutes_from_the_transcript(self):
        runs, _, _ = self.build(pr_comments_records(), {})
        self.assertEqual(len(runs), 1)
        run = runs[0]
        self.assertEqual(
            (run.skill, run.mode, run.money_usd),
            (PR_COMMENTS, "auto-solve", HAIKU_MILLION_OUTPUT_USD))
        self.assertRegex(run.run_id, r"^[0-9a-f]{12}$")
        self.assertIsNotNone(run.developer_minutes)
        self.assertIsNotNone(run.harness_minutes)

    def test_should_give_the_same_run_id_to_the_same_transcript_run_on_every_build(self):
        first, _, _ = self.build(pr_comments_records(), {})
        second, _, _ = self.build(pr_comments_records(), {})
        self.assertEqual(first[0].run_id, second[0].run_id)

    def test_should_read_a_run_with_no_counts_row_as_pending_with_no_defect_entry(self):
        runs, defects, _ = self.build(pr_comments_records(), {})
        self.assertEqual(runs[0].pr_state, report.PR_PENDING)
        self.assertNotIn(runs[0].run_id, defects)

    def test_should_read_each_counts_row_shape_into_its_pr_state_and_defect_count(self):
        run_id = self.build(pr_comments_records(), {})[0][0].run_id
        cases = [
            ({"injected_defects": 2}, report.PR_MERGED, 2),
            ({"injected_defects_unavailable": 1}, report.PR_MERGED, None),
            ({"money_usd": 1.5, "period_start": "2026-11-20T00:00:00Z"},
             report.PR_NONE, None),
        ]
        for row, state, count in cases:
            with self.subTest(row=row):
                runs, defects, _ = self.build(
                    pr_comments_records(), {run_id: row})
                self.assertEqual(runs[0].pr_state, state)
                if count is None:
                    self.assertNotIn(run_id, defects) if (
                        state == report.PR_NONE) else self.assertIsNone(
                        defects[run_id])
                else:
                    self.assertEqual(defects[run_id], count)

    def test_should_map_a_group_runs_nested_run_to_its_run_id(self):
        records = [
            typed("10:00:00", f"/{IMPLEMENT}"),
            invokes("10:01:00", ADDRESS_VERDICTS),
            priced("10:02:00"),
            done("10:03:00", ADDRESS_VERDICTS),
            done("10:09:00", IMPLEMENT),
        ]
        runs, _, nested = self.build(records, {})
        group = next(run for run in runs if run.skill == IMPLEMENT)
        self.assertEqual(
            [run.skill for run in nested[group.run_id]],
            [ADDRESS_VERDICTS])
        self.assertEqual(
            nested[group.run_id][0].money_usd, HAIKU_MILLION_OUTPUT_USD)

    def test_should_skip_a_transcript_that_never_runs_a_code_writing_skill(self):
        records = [typed("10:00:00", "hello"), said("10:01:00", "hi")]
        runs, defects, nested = self.build(records, {})
        self.assertEqual((runs, defects, nested), ([], {}, {}))


class CliTest(unittest.TestCase):

    def run_cli(self, records, counts):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "projects" / "demo"
            root.mkdir(parents=True)
            write_transcript(root, "session", records)
            counts_path = Path(tmp) / "counts.json"
            if counts is not None:
                counts_path.write_text(json.dumps(counts))
            out = io.StringIO()
            code = cli.main(
                ["--transcripts-root", str(Path(tmp) / "projects"),
                 "--counts", str(counts_path),
                 "--caps-root", str(Path(tmp) / "no-caps")],
                out=out)
            return code, out.getvalue()

    def test_should_print_the_report_row_of_a_transcript_run_and_exit_zero(self):
        code, text = self.run_cli(pr_comments_records(), None)
        self.assertEqual(code, 0)
        self.assertIn(f"{PR_COMMENTS} auto-solve", text)

    def test_should_say_when_no_code_writing_run_was_found(self):
        code, text = self.run_cli([typed("10:00:00", "hello")], None)
        self.assertEqual(code, 0)
        self.assertIn("no code-writing runs", text)


if __name__ == "__main__":
    unittest.main()
