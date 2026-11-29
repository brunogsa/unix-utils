#!/usr/bin/env python3
"""Tests for the finding counts and drop-stage trace a capture
records from a review run's verdict file, and for the report
lines that show them.

Fixtures: a quality-gate transcript and its verdict file in a
temp dir, one merged PR whose comments are injected, stores in
the same temp dir. Nothing here calls gh or reads ~/.claude.

Usage:
  ./run-tests.py <path to this file>
"""

import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).parent))

load_script = __import__("script_loader").load_script
capture_tests = __import__("test_capture_review_measures")

report = load_script("review_measures_report", "review_measures_report.py")

CACHE_LINE_HASH = "0a33f551e4cd"


def comment_on(url, comment_id, path, cited_line):
    return {**capture_tests.human_comment(url, comment_id),
            "path": path, "cited_line": cited_line}


def quality_gate_line(stores, root):
    """The quality-gate line of the report over stores."""
    inputs = report.read_stores(stores, [root / "skills"])
    text = report.render_report(
        inputs.records, inputs.caps, inputs.pointers, gaps=inputs.gaps)
    [line] = [line for line in text.splitlines()
              if line.startswith("  quality-gate:")]
    return line


def pr_line(stores, root):
    """The merged-PR line of the report over stores."""
    inputs = report.read_stores(stores, [root / "skills"])
    text = report.render_report(
        inputs.records, inputs.caps, inputs.pointers, gaps=inputs.gaps)
    [line] = [line for line in text.splitlines() if line.startswith("PR ")]
    return line


class ReportedFindingCountsTest(capture_tests.VerdictCaptureFixture, unittest.TestCase):
    def test_should_make_the_run_capture_record_that_run_s_raw_confirmed_and_final_finding_counts_and_the_report_show_them_per_merged_pr_and_review_skill_when_the_capture_reads_a_review_run_s_verdict_file(self):
        self.write_verdict(capture_tests.verdict_text(
            ["Important", "Nit", "Nit", "Nit", "Nit"],
            [capture_tests.dropped_line(
                "Stale cache", "src/cache.ts", 9, "bug hunt", "0123456789ab"),
             capture_tests.dropped_line(
                 "Odd name", "src/a.ts", 3, "confirmation at 0.6", "1123456789ab"),
             capture_tests.dropped_line(
                 "Wrong type", "src/b.ts", 4, "confirmation at 0.7", "2123456789ab"),
             capture_tests.dropped_line(
                 "Unused prop", "src/c.ts", 5, "nit cap", "3123456789ab")]))

        self.capture_run(
            [self.write_review_transcript()],
            [capture_tests.human_comment(f"{capture_tests.pr_url(7)}#c1")])

        self.assertIn(
            "findings raw 9, confirmed 6, final 5",
            quality_gate_line(self.stores, self.root))


class FinalFindingsPerSeverityTest(capture_tests.VerdictCaptureFixture, unittest.TestCase):
    def test_should_count_a_verdict_s_final_Important_findings_apart_from_its_final_Recommended_findings_by_the_first_tag_of_each_finding_heading_and_save_both_in_the_run_s_finding_counts(self):
        self.write_verdict(capture_tests.verdict_text(
            ["Important", "Recommended", "Nit", "Important", "Recommended",
             "Recommended"],
            [capture_tests.dropped_line(
                "Unused prop", "src/c.ts", 5, "nit cap", "3123456789ab")]))

        read = report.review_verdict_counts.read_verdict_counts(
            self.work / capture_tests.VERDICT_NAME)
        self.capture_run(
            [self.write_review_transcript()],
            [capture_tests.human_comment(f"{capture_tests.pr_url(7)}#c1")])

        self.assertEqual(2, read["finding_counts"]["important"])
        self.assertEqual(3, read["finding_counts"]["recommended"])
        self.assertEqual(6, read["finding_counts"]["final"])
        run_values = report.review_runs.read_run_values(
            self.stores.run_values_folder / report.review_runs.RUN_VALUES_FILE_NAME)
        [[saved]] = [list(runs.values()) for runs in run_values.values()]
        self.assertEqual(
            (2, 3),
            (saved["finding_counts"]["important"],
             saved["finding_counts"]["recommended"]))


class SeverityOfAddressedFindingsTest(capture_tests.VerdictCaptureFixture, unittest.TestCase):
    def test_should_count_a_finding_s_severity_even_when_address_verdicts_put_a_Done_or_AI_mark_before_it(self):
        text = capture_tests.verdict_text(
            ["Important", "Recommended", "Important", "Nit"], [])
        text = text.replace("### 1. ", "### 1. [Done]")
        text = text.replace("### 2. ", "### 2. [AI!: split it]")
        self.write_verdict(text)

        read = report.review_verdict_counts.read_verdict_counts(
            self.work / capture_tests.VERDICT_NAME)

        self.assertEqual(
            (4, 2, 1),
            (read["finding_counts"]["final"],
             read["finding_counts"]["important"],
             read["finding_counts"]["recommended"]))


class SeverityCountsOfPrTest(capture_tests.VerdictCaptureFixture, unittest.TestCase):
    def test_should_show_a_merged_PR_s_final_Important_and_Recommended_counts_in_its_report_line_when_its_review_run_s_verdict_file_is_readable(self):
        self.write_verdict(capture_tests.verdict_text(
            ["Important", "Recommended", "Nit", "Recommended"], []))

        self.capture_run(
            [self.write_review_transcript()],
            [capture_tests.human_comment(f"{capture_tests.pr_url(7)}#c1")])

        self.assertIn(
            "important findings 1, recommended findings 2",
            pr_line(self.stores, self.root))

    def test_should_show_no_Important_or_Recommended_count_never_zero_for_a_merged_PR_with_no_review_run(self):
        self.capture_run(
            [], [capture_tests.human_comment(f"{capture_tests.pr_url(7)}#c1")])

        line = pr_line(self.stores, self.root)

        self.assertNotIn("important findings", line)
        self.assertNotIn("recommended findings", line)


class SeverityCountsUnavailableTest(capture_tests.VerdictCaptureFixture, unittest.TestCase):
    def test_should_show_Important_and_Recommended_counts_as_unavailable_not_as_no_review_run_when_the_review_run_s_verdict_file_is_gone(self):
        self.capture_run(
            [self.write_review_transcript()],
            [capture_tests.human_comment(f"{capture_tests.pr_url(7)}#c1")])

        line = pr_line(self.stores, self.root)

        self.assertIn(
            "important findings unavailable, recommended findings unavailable",
            line)


class EscapeDropStageTraceTest(capture_tests.VerdictCaptureFixture, unittest.TestCase):
    def test_should_make_the_report_show_the_stage_that_dropped_it_when_a_captured_escape_s_pr_comment_matches_by_path_and_cited_line_content_a_dropped_line_of_a_run_of_the_same_review_skill_done_before_that_comment(self):
        pr = capture_tests.pr_url(7)
        self.write_verdict(capture_tests.verdict_text(
            ["Important"],
            [capture_tests.dropped_line(
                "Cache read skips the key check", "src/cache.ts", 9,
                "confirmation at 0.6", CACHE_LINE_HASH),
             capture_tests.dropped_line(
                 "Cache read can return stale data", "src/cache.ts", 9,
                 "nit cap", CACHE_LINE_HASH)]))

        self.capture_run([self.write_review_transcript()], [
            comment_on(f"{pr}#c1", 2001, "src/cache.ts", "cache.get(key)"),
            comment_on(f"{pr}#c2", 2002, "src/queue.ts", "queue.drain()")])

        record = self.stored_record()
        self.assertEqual(2, record["escapes"])
        self.assertEqual(1, record["escapes_dropped_by_confirmation_quality_gate"])
        self.assertEqual(1, record["escapes_dropped_by_nit_cap_quality_gate"])
        self.assertEqual(0, record["escapes_dropped_by_bug_hunt_quality_gate"])
        self.assertIn(
            "escapes dropped by bug hunt 0, confirmation 1, nit cap 1",
            quality_gate_line(self.stores, self.root))


class UnavailableVerdictTest(capture_tests.VerdictCaptureFixture, unittest.TestCase):
    def write_transcript_in(self, name):
        """A quality-gate transcript like the fixture's, whose
        working folder is its own subfolder named name."""
        folder = self.work / name
        folder.mkdir()
        path = self.root / f"session-{name}.jsonl"
        records = [
            {**capture_tests.transcript_record("user", "09:00", "/quality-gate"),
             "gitBranch": capture_tests.HEAD_BRANCH, "cwd": str(folder)},
            capture_tests.transcript_record("assistant", "09:30", [
                {"type": "text",
                 "text": f"Verdict written to {capture_tests.VERDICT_NAME}\n"
                 "<!-- claude-done: quality-gate -->"}])]
        path.write_text("".join(json.dumps(record) + "\n" for record in records))
        return path, folder / capture_tests.VERDICT_NAME

    def test_should_make_S1_s_report_show_that_run_s_three_counts_and_the_drop_stage_of_an_escape_no_readable_run_traces_as_unavailable_if_a_run_s_verdict_file_is_gone_before_the_capture_reads_it_or_has_no_Dropped_heading(self):
        pr = capture_tests.pr_url(7)
        gone, _ = self.write_transcript_in("gone")
        old, old_verdict = self.write_transcript_in("old")
        old_verdict.write_text("### 1. 🟢 [Nit] `src/a.ts:1-1`\n\nBody.\n")
        readable, readable_verdict = self.write_transcript_in("readable")
        readable_verdict.write_text(capture_tests.verdict_text(
            ["Important"],
            [capture_tests.dropped_line(
                "Cache read skips the key check", "src/cache.ts", 9,
                "confirmation at 0.6", CACHE_LINE_HASH)]))
        comments = [
            comment_on(f"{pr}#c1", 2001, "src/cache.ts", "cache.get(key)"),
            comment_on(f"{pr}#c2", 2002, "src/queue.ts", "queue.drain()")]

        self.capture_run([gone, old, readable], comments)

        record = self.stored_record()
        self.assertEqual(2, record["findings_unavailable_quality_gate"])
        for key in ("raw", "confirmed", "final"):
            self.assertNotIn(f"{key}_findings_quality_gate", record)
        self.assertEqual(1, record["escapes_dropped_by_confirmation_quality_gate"])
        self.assertEqual(1, record["escapes_dropped_unavailable_quality_gate"])
        line = quality_gate_line(self.stores, self.root)
        self.assertIn(
            "findings raw unavailable, confirmed unavailable, final unavailable",
            line)
        self.assertIn(
            "escapes dropped by bug hunt 0, confirmation 1, nit cap 0, "
            "unavailable 1", line)

        readable_verdict.unlink()
        self.capture_run([gone, old, readable], comments)

        self.assertEqual(record, self.stored_record())


if __name__ == "__main__":
    unittest.main()
