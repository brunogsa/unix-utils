#!/usr/bin/env python3
"""Tests for backfill-review-measures.py and the baseline it
writes and the report reads.

Fixtures: synthetic run values, transcripts and skills in a temp
dir. Every reader, both stores, the clock and the repo list are
injected, so nothing here calls gh, reads ~/.claude or touches a
real repo.

Usage:
  ./run-tests.py <path to this file>
"""

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

review_baseline = __import__("review_baseline")
review_runs = __import__("review_runs")
learning_store = review_runs.learning_store()


def _load(module_name, file_name):
    spec = importlib.util.spec_from_file_location(module_name, SCRIPTS / file_name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


capture = _load("capture_review_measures", "capture-review-measures.py")
backfill = _load("backfill_review_measures", "backfill-review-measures.py")
report = _load("review_measures_report", "review_measures_report.py")

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
REPO = "example/repo"
HARNESS_MINUTES = 20


def identity_classifier(*, pr, pages):
    return pages


class BackfillFixture(unittest.TestCase):
    """The injected stores, readers and clock; holds no test."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        history = self.root / "usage-history"
        history.mkdir()
        self.stores = capture.Stores(
            counts_path=history / "review-counts.json",
            pointers_folder=self.root / "review-pointers",
            run_values_folder=self.root / "run-values",
            learning_folder=self.root / learning_store.LEARNING_FOLDER_NAME,
        )
        for made in (self.stores.pointers_folder, self.stores.run_values_folder):
            made.mkdir()
        self.baseline_path = history / "review-baseline.json"
        self.transcripts = self.root / "transcripts"
        self.transcripts.mkdir()
        self.repos_path = self.root / "repos.txt"
        self.repos_path.write_text("")

    def write_transcript(self, name, first_timestamp):
        path = self.transcripts / name
        records = [
            {"type": "summary", "summary": "no timestamp on this record"},
            {"type": "user", "timestamp": first_timestamp,
             "message": {"role": "user", "content": "/auto-review"}},
        ]
        path.write_text("".join(json.dumps(record) + "\n" for record in records))
        return path

    def save_runs(self, minutes_by_skill):
        """Write saved run values: one run per listed developer
        minutes value, each under its own PR, as an earlier
        capture saves them."""
        saved = {}
        for skill, developer_minutes in minutes_by_skill.items():
            for index, minutes in enumerate(developer_minutes):
                pr_url = f"https://github.com/{REPO}/pull/{skill}-{index}"
                saved[pr_url] = {f"session-{index}.jsonl:{skill}": {
                    "skill": skill, "start": "2026-11-01T09:00:00Z",
                    "end": "2026-11-01T10:00:00Z",
                    "developer_minutes": minutes,
                    "harness_minutes": HARNESS_MINUTES}}
        (self.stores.run_values_folder / review_runs.RUN_VALUES_FILE_NAME).write_text(
            json.dumps(saved))

    def readers(self, transcripts, classify_comments=identity_classifier):
        return capture.Readers(
            search_prs=lambda repo, since: [],
            fetch_comment_pages=lambda pr: [],
            runs_for_pr=lambda pr: [],
            changed_transcripts=lambda since: list(transcripts),
            runs_in_transcript=lambda path, prs: [],
            is_headroom_go=lambda: True,
            classify_comments=classify_comments,
            fetch_review_submit=None)

    def run_backfill(self, readers):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = backfill.main(
                stores=self.stores, readers=readers,
                repos_path=self.repos_path, now=NOW,
                runner=github_runner({}, {}))
        return exit_code, output.getvalue()

    def read_baseline(self):
        return json.loads(self.baseline_path.read_text())


class BackfillTest(BackfillFixture):
    def test_should_write_the_oldest_transcript_s_date_to_the_baseline_file_once_and_keep_it_on_a_later_backfill_while_recomputing_each_skill_s_percentiles(self):
        oldest = self.write_transcript("oldest.jsonl", "2026-09-01T23:30:00Z")
        newer = self.write_transcript("newer.jsonl", "2026-11-20T08:00:00Z")
        self.save_runs({"auto-review": [10] * 8 + [40] * 2})

        first_exit_code, _ = self.run_backfill(self.readers([newer, oldest]))
        first = self.read_baseline()
        self.save_runs({"auto-review": [10] * 18 + [40] * 2})
        second_exit_code, _ = self.run_backfill(self.readers([newer]))
        second = self.read_baseline()

        self.assertEqual((0, 0), (first_exit_code, second_exit_code))
        self.assertEqual("2026-09-01", first["oldest_transcript_date"])
        self.assertEqual("2026-09-01", second["oldest_transcript_date"])
        self.assertEqual(set(capture.REVIEW_SKILLS), set(first["skills"]))
        self.assertEqual(
            {"p90_developer_minutes": 40, "p90_harness_minutes": HARNESS_MINUTES,
             "direct_runs": 10}, first["skills"]["auto-review"])
        self.assertEqual(
            {"p90_developer_minutes": 10, "p90_harness_minutes": HARNESS_MINUTES,
             "direct_runs": 20}, second["skills"]["auto-review"])
        self.assertEqual(
            {"p90_developer_minutes": None, "p90_harness_minutes": None,
             "direct_runs": 0}, second["skills"]["metrics-review"])

    def test_should_not_write_the_baseline_file_when_a_source_of_the_backfill_s_capture_failed(self):
        self.repos_path.write_text(f"{REPO}\n")
        transcript = self.write_transcript("only.jsonl", "2026-10-01T08:00:00Z")
        self.save_runs({"auto-review": [10]})
        no_classifier = self.readers([transcript], classify_comments=None)

        exit_code, output = self.run_backfill(no_classifier)
        written_when_absent = self.baseline_path.exists()
        self.baseline_path.write_text('{"oldest_transcript_date": "2026-08-01"}\n')
        before = self.baseline_path.read_bytes()
        self.run_backfill(no_classifier)

        self.assertEqual(1, exit_code)
        self.assertIn(f"github:{REPO}", output.replace(" ", ""))
        self.assertIn("could not be read", output)
        self.assertFalse(written_when_absent)
        self.assertEqual(before, self.baseline_path.read_bytes())

    def test_should_search_only_PRs_merged_on_or_after_90_days_before_now_when_the_backfill_runs(self):
        self.repos_path.write_text(f"{REPO}\n")
        searches = []
        found = [
            ("kept", 21, datetime(2026, 8, 20, 9, 0, tzinfo=timezone.utc)),
            ("dropped", 22, datetime(2026, 8, 19, 23, 0, tzinfo=timezone.utc)),
            ("still open", 23, None)]

        def search_prs(repo, since):
            searches.append((repo, since))
            return [
                {"url": f"https://github.com/{REPO}/pull/{number}", "number": number,
                 "merged_at": None if merged_at is None else merged_at.timestamp(),
                 "merged_sha": None if merged_at is None else "9f2c4e7a" * 5,
                 "state": "closed" if merged_at else "open"}
                for _, number, merged_at in found]

        readers = self.readers([])._replace(search_prs=search_prs)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            backfill.main(
                stores=self.stores, readers=readers,
                repos_path=self.repos_path, runner=github_runner({}, {}),
                now=datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc))

        secret = learning_store.read_secret(self.stores.pointers_folder / "hmac-secret")
        counted = set(learning_store.read_counts(self.stores.counts_path))
        self.assertEqual(
            [(REPO, datetime(2026, 8, 20, 12, 0, tzinfo=timezone.utc))], searches)
        self.assertEqual(
            {learning_store.id_for_pr(f"https://github.com/{REPO}/pull/21", secret)}, counted)

    def test_should_describe_the_backfill_when_help_is_requested(self):
        script = SCRIPTS / "backfill-review-measures.py"

        result = subprocess.run(
            [sys.executable, str(script), "--help"],
            capture_output=True, text=True, check=False)

        self.assertEqual(0, result.returncode)
        self.assertIn("Backfill the review measures", result.stdout)

    def test_should_link_a_review_run_to_a_PR_still_open_at_backfill_time_though_it_counts_only_merged_PRs(self):
        self.repos_path.write_text(f"{REPO}\n")
        open_url = f"https://github.com/{REPO}/pull/31"
        merged_url = f"https://github.com/{REPO}/pull/32"
        found = [
            {"url": open_url, "number": 31, "merged_at": None,
             "merged_sha": None, "state": "open"},
            {"url": merged_url, "number": 32,
             "merged_at": datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc).timestamp(),
             "merged_sha": "9f2c4e7a" * 5, "state": "closed"}]
        linkable_urls = []

        def runs_in_transcript(path, prs):
            linkable_urls.extend(pr["url"] for pr in prs)
            return []

        transcript = self.write_transcript("session-1.jsonl", "2026-11-01T09:00:00Z")
        readers = self.readers([transcript])._replace(
            search_prs=lambda repo, since: found,
            runs_in_transcript=runs_in_transcript)

        self.run_backfill(readers)

        secret = learning_store.read_secret(self.stores.pointers_folder / "hmac-secret")
        self.assertEqual([open_url, merged_url], linkable_urls)
        self.assertEqual(
            {learning_store.id_for_pr(merged_url, secret)},
            set(learning_store.read_counts(self.stores.counts_path)))


PR_REVIEW_FOOTER = "gerado por IA, revisado pelo usuário"
ADDRESS_SKILL_SIGNATURE = "_via Claude Code (`address-pr-comments`) -_"


def github_runner(reviews_by_pr_number, inline_comments_by_review_id, read_paths=None):
    """A GitHub runner answering the PR reviews list, the PR's
    inline comments (each naming its review); any other path
    answers 404. Every path read is appended to read_paths."""
    def runner(path):
        route = path.split("?")[0].split("/")
        if read_paths is not None:
            read_paths.append("/".join(route))
        if route[-1] == "reviews":
            return 200, reviews_by_pr_number.get(int(route[-2]), [])
        if route[-1] == "comments" and route[-3] == "pulls":
            return 200, [
                {**comment, "pull_request_review_id": review["id"]}
                for review in reviews_by_pr_number.get(int(route[-2]), [])
                for comment in inline_comments_by_review_id.get(review["id"], [])]
        return 404, {"message": "Not Found"}
    return runner


def inline_comment(body):
    return {"id": 9000, "body": body}


class FootedReviewRunsTest(BackfillFixture):
    def test_should_read_a_submitted_GitHub_review_with_a_footed_inline_comment_as_a_pr_review_run_when_the_backfill_runs(self):
        pr = {"url": f"https://github.com/{REPO}/pull/51", "number": 51}
        submitted = {
            7001: "2026-09-10T09:00:00Z", 7002: "2026-09-10T09:05:00Z",
            7003: None, 7004: "2026-09-10T09:15:00Z",
            7005: "2026-09-11T10:00:00Z", 7006: "2026-09-12T11:00:00Z"}
        reviews = {51: [{"id": review_id, "submitted_at": submitted_at}
                        for review_id, submitted_at in submitted.items()]}
        footed = inline_comment(f"Retry never stops.\n\n{PR_REVIEW_FOOTER}")
        inline = {
            7001: [inline_comment("A nit."), footed],
            7002: [inline_comment("Rename this.")],
            7003: [footed],
            7004: [inline_comment(f"Fixed.\n\n{ADDRESS_SKILL_SIGNATURE}")],
            7005: [inline_comment(unicodedata.normalize(
                "NFD", f"Queue is empty.\n\n{PR_REVIEW_FOOTER}"))],
            7006: [footed]}
        transcript_run = review_runs.Run(
            capture.parse_ts("2026-09-12T10:00:00Z"),
            capture.parse_ts("2026-09-12T10:30:00Z"), True,
            capture.parse_ts("2026-09-12T10:30:00Z"), "pr-review", "7006")
        readers = self.readers([])._replace(runs_for_pr=lambda pr: [transcript_run])

        read_paths = []
        wrapped = backfill.read_footed_review_runs(
            readers, github_runner(reviews, inline, read_paths), capture)
        runs = wrapped.runs_for_pr(pr=pr)

        def submitted_run(review_id):
            moment = capture.parse_ts(submitted[review_id])
            return review_runs.Run(
                moment, moment, True, moment, "pr-review", str(review_id))

        self.assertEqual(
            [transcript_run, submitted_run(7001), submitted_run(7005)], runs)
        self.assertCountEqual(
            [f"repos/{REPO}/pulls/51/reviews", f"repos/{REPO}/pulls/51/comments"],
            read_paths)

    def test_should_skip_a_pending_GitHub_review_that_carries_no_submitted_at_field_and_still_read_the_PR_s_submitted_reviews(self):
        pr = {"url": f"https://github.com/{REPO}/pull/52", "number": 52}
        reviews = {52: [
            {"id": 7101, "state": "PENDING"},
            {"id": 7102, "state": "COMMENTED", "submitted_at": "2026-09-14T15:20:00Z"}]}
        footed = inline_comment(f"Retry never stops.\n\n{PR_REVIEW_FOOTER}")
        inline = {7101: [footed], 7102: [footed]}
        readers = self.readers([])._replace(runs_for_pr=lambda pr: [])

        wrapped = backfill.read_footed_review_runs(
            readers, github_runner(reviews, inline), capture)
        runs = wrapped.runs_for_pr(pr=pr)

        moment = capture.parse_ts("2026-09-14T15:20:00Z")
        self.assertEqual(
            [review_runs.Run(moment, moment, True, moment, "pr-review", "7102")],
            runs)


AC7_NOW = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)
FOOTED_COMMENT_BODY = f"The retry never stops.\n\n{PR_REVIEW_FOOTER}"


def github_comment(comment_id, pr_number, created_at, body, login="teammate-dev"):
    return {
        "id": comment_id, "body": body, "created_at": created_at,
        "html_url": f"https://github.com/{REPO}/pull/{pr_number}#discussion_r{comment_id}",
        "user": {"login": login, "type": "User"}}


def ac7_pr(number, merged_at, min_author_at):
    return {
        "url": f"https://github.com/{REPO}/pull/{number}", "number": number,
        "merged_at": capture.parse_ts(merged_at), "merged_sha": "9f2c4e7a" * 5,
        "state": "closed", "head_branch": f"feature-{number}", "repo": REPO,
        "opened_at": capture.parse_ts(min_author_at), "closed_at": capture.parse_ts(merged_at),
        "min_author_at": capture.parse_ts(min_author_at)}


# Per PR number: merged at, then the minimum author date.
AC7_PRS = {
    41: ("2026-11-10T12:00:00Z", "2026-10-25T08:00:00Z"),
    42: ("2026-11-02T12:00:00Z", "2026-10-17T08:00:00Z"),
    43: ("2026-10-28T12:00:00Z", "2026-10-21T08:00:00Z"),
    44: ("2026-10-25T12:00:00Z", "2026-10-14T08:00:00Z"),
    45: ("2026-09-15T12:00:00Z", "2026-09-05T08:00:00Z")}

AC7_COMMENTS = {
    41: [github_comment(4101, 41, "2026-11-08T10:00:00Z", "The retry never stops.")],
    42: [github_comment(4201, 42, "2026-10-30T10:00:00Z", "The retry never stops.")],
    43: [github_comment(4301, 43, "2026-10-26T10:00:00Z", "The retry never stops."),
         github_comment(4302, 43, "2026-10-26T10:05:00Z", "Rename this variable.")],
    44: [github_comment(4401, 44, "2026-10-22T10:00:00Z", "The retry never stops.")],
    45: [github_comment(4501, 45, "2026-09-10T08:55:00Z", FOOTED_COMMENT_BODY,
                        login="developer"),
         github_comment(4502, 45, "2026-09-12T10:00:00Z", "The retry never stops.")]}

# The fake classifier's verdict per comment id.
BEHAVIOR_CHANGING_COMMENT_IDS = {4101, 4201, 4301, 4401, 4502}


def judging_classifier(*, pr, pages):
    return [[{**comment,
              "changes_behavior": comment["id"] in BEHAVIOR_CHANGING_COMMENT_IDS,
              "names_stated_requirement": False, "asks_new_requirement": False,
              "matches_ai_finding": False, "code_pushed_at": None}
             for comment in page] for page in pages]


class AcSevenBackfillTest(BackfillFixture):
    def write_run_transcript(self, name, first_at, done_at):
        """One auto-review run, first_at to done_at, with a
        developer turn in the middle."""
        def record(kind, at, text):
            return {"type": kind, "timestamp": at, "message": {"role": kind, "content": text}}
        middle = datetime.fromtimestamp(
            (capture.parse_ts(first_at) + capture.parse_ts(done_at)) / 2, timezone.utc)
        records = [
            record("user", first_at, "/auto-review"),
            record("assistant", first_at.replace("00:00Z", "02:00Z"), "Reviewing."),
            record("user", middle.strftime("%Y-%m-%dT%H:%M:%SZ"), "Go on."),
            record("assistant", done_at, "<!-- claude-done: auto-review -->")]
        path = self.transcripts / name
        path.write_text("".join(json.dumps(item) + "\n" for item in records))
        return path

    def render(self):
        inputs = report.read_stores(self.stores, [self.root / "skills"])
        return inputs, report.render_report(
            inputs.records, inputs.caps, inputs.pointers, gaps=inputs.gaps)

    def block_of(self, text, pr_number):
        """The PR's header line and its indented lines."""
        lines = text.splitlines()
        (start,) = [index for index, line in enumerate(lines)
                    if line.startswith(f"PR https://github.com/{REPO}/pull/{pr_number} ")]
        block = [lines[start]]
        for line in lines[start + 1:]:
            if not line.startswith("  "):
                break
            block.append(line)
        return "\n".join(block)

    def stored_count(self, pr_number, key):
        secret = learning_store.read_secret(self.stores.pointers_folder / "hmac-secret")
        counts = learning_store.read_counts(self.stores.counts_path)
        pr_id = learning_store.id_for_pr(f"https://github.com/{REPO}/pull/{pr_number}", secret)
        return counts[pr_id].get(key)

    def test_should_count_PR_comments_and_pr_review_s_escapes_back_90_days_and_the_local_review_skills_escapes_and_transcript_derived_values_only_back_to_the_oldest_transcript_when_the_backfill_runs_on_the_work_repo(self):
        self.repos_path.write_text(f"{REPO}\n")
        oldest = self.write_run_transcript("oldest.jsonl", "2026-10-20T08:00:00Z", "2026-10-20T08:30:00Z")
        run_a = self.write_run_transcript("run-a.jsonl", "2026-11-05T09:00:00Z", "2026-11-05T09:20:00Z")
        run_b = self.write_run_transcript("run-b.jsonl", "2026-10-22T09:00:00Z", "2026-10-22T09:30:00Z")
        transcript_runs = {
            "run-a.jsonl": (41, "2026-11-05T09:00:00Z", "2026-11-05T09:20:00Z"),
            "run-b.jsonl": (42, "2026-10-22T09:00:00Z", "2026-10-22T09:30:00Z")}

        def runs_in_transcript(path, prs):
            if path.name not in transcript_runs:
                return []
            number, start, end = transcript_runs[path.name]
            return [{"pr_url": f"https://github.com/{REPO}/pull/{number}",
                     "transcript": str(path), "skill": "auto-review",
                     "start": capture.parse_ts(start), "end": capture.parse_ts(end)}]

        reviews = {
            43: [{"id": 7201, "submitted_at": "2026-10-24T09:00:00Z"}],
            45: [{"id": 7101, "submitted_at": "2026-09-10T09:00:00Z"}]}
        inline = {7201: [inline_comment("Rename this.")],
                  7101: [inline_comment(FOOTED_COMMENT_BODY)]}
        runner = github_runner(reviews, inline)
        readers = self.readers([oldest, run_a, run_b], classify_comments=judging_classifier)
        readers = readers._replace(
            search_prs=lambda repo, since: [
                ac7_pr(number, *dates) for number, dates in AC7_PRS.items()],
            fetch_comment_pages=lambda pr: [[
                capture.comment_as_read(comment, is_review_comment=True)
                for comment in AC7_COMMENTS[pr["number"]]]],
            runs_in_transcript=runs_in_transcript, runs_for_pr=None,
            fetch_review_submit=capture.github_readers(
                runner=runner, login="developer").fetch_review_submit)

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = backfill.main(
                stores=self.stores, readers=readers, repos_path=self.repos_path,
                now=AC7_NOW, runner=runner)
        inputs, text = self.render()

        self.assertEqual((0, ""), (exit_code, output.getvalue()))
        self.assertEqual("2026-10-20", inputs.gaps.oldest_transcript)
        block_a = self.block_of(text, 41)
        self.assertIn("escapes 1", block_a)
        self.assertRegex(block_a, r"auto-review: developer minutes \d+ \(no cap\), harness minutes \d+ \(no cap\)")
        block_b = self.block_of(text, 42)
        self.assertEqual("2026-10-17T08:00:00Z", self.stored_count(42, "min_author_at"))
        self.assertIn("auto-review: developer minutes unavailable, "
                      "harness minutes unavailable, money unavailable", block_b)
        self.assertIn("escapes 1", block_b)
        block_c = self.block_of(text, 43)
        self.assertIn("escapes 0", block_c)
        self.assertIn("no review run 1", block_c)
        self.assertNotIn("  auto-review:", block_c)
        self.assertNotIn("  pr-review:", block_c)
        self.assertIn("style suggestions 0", block_c)
        block_d = self.block_of(text, 44)
        self.assertEqual("2026-10-14T08:00:00Z", self.stored_count(44, "min_author_at"))
        for measure in ("developer minutes", "harness minutes", "money"):
            self.assertIn(f"{measure} unavailable", block_d)
        block_e = self.block_of(text, 45)
        self.assertIn("escapes 1", block_e)
        self.assertIn("no review run 0", block_e)


class BaselineReportTest(BackfillFixture):
    def write_caps(self, frontmatter):
        skill = self.root / "skills" / "auto-review"
        skill.mkdir(parents=True, exist_ok=True)
        (skill / "SKILL.md").write_text(f"---\nname: auto-review\n{frontmatter}---\n")

    def render(self):
        inputs = report.read_stores(self.stores, [self.root / "skills"])
        text = report.render_report(
            inputs.records, inputs.caps, inputs.pointers, gaps=inputs.gaps)
        return inputs, text

    def baseline_line(self, text, skill):
        prefix = f"backfill baseline {skill}:"
        (line,) = [line for line in text.splitlines() if line.startswith(prefix)]
        return line

    def test_should_flag_a_breach_only_for_a_minutes_cap_s_value_and_never_for_the_run_count_beside_it(self):
        self.write_caps("cap-developer-minutes: 30\ncap-developer-minutes-runs: 5\n")
        inputs, _ = self.render()
        record = report.PrRecord(
            pr_id="pr-3f9a1c", merged_at="2026-11-02T15:00:00Z", escapes=0,
            style_suggestions=0, invalid_suggestions=0, unreviewed_code_bugs=0,
            runs=[report.SkillRun(
                "auto-review", 100, 20, None, "2026-11-01T10:00:00Z")],
            skill_escapes={"auto-review": []})

        text = report.render_report([record], inputs.caps)

        self.assertEqual({"auto-review": {"developer_minutes": 30}}, inputs.caps)
        self.assertEqual(
            ["BREACH pr-3f9a1c: auto-review developer minutes 100 exceeds cap 30"],
            [line for line in text.splitlines() if "BREACH" in line])

    def test_should_compute_each_review_skill_s_90th_percentile_direct_run_for_developer_minutes_and_harness_minutes_and_the_report_should_show_it_beside_no_cap_until_a_cap_is_committed_when_the_backfill_runs(self):
        self.save_runs({
            "auto-review": [10] * 8 + [40] * 2,
            "pr-review": [10] * 9,
            "quality-gate": [15] * 4})
        self.run_backfill(self.readers([]))

        _, before_cap = self.render()
        self.write_caps("cap-developer-minutes: 40\ncap-developer-minutes-runs: 10\n")
        _, after_cap = self.render()

        self.assertEqual(
            "backfill baseline auto-review: developer minutes p90 40 (no cap), "
            "harness minutes p90 20 (no cap)",
            self.baseline_line(before_cap, "auto-review"))
        self.assertEqual(
            "backfill baseline pr-review: developer minutes p90 10, 9 runs (no cap), "
            "harness minutes p90 20, 9 runs (no cap)",
            self.baseline_line(before_cap, "pr-review"))
        self.assertEqual(
            "backfill baseline quality-gate: developer minutes p90 15, 4 runs (no cap), "
            "harness minutes p90 20, 4 runs (no cap)",
            self.baseline_line(before_cap, "quality-gate"))
        for empty_skill in ("code-review-pipeline", "metrics-review"):
            self.assertEqual(
                f"backfill baseline {empty_skill}: "
                "no cap - 0 direct runs in the backfill",
                self.baseline_line(before_cap, empty_skill))
        self.assertNotIn("BREACH", before_cap)
        self.assertEqual(
            "backfill baseline auto-review: developer minutes p90 40 (cap 40, 10 runs), "
            "harness minutes p90 20 (no cap)",
            self.baseline_line(after_cap, "auto-review"))
        self.assertNotIn("BREACH", after_cap)

    def save_marked_runs(self, skill, runs):
        """Saved run values of one skill; runs is a list of
        (developer minutes, inner_leg or None for no mark)."""
        saved = {}
        for index, (minutes, inner_leg) in enumerate(runs):
            run = {"skill": skill, "start": "2026-11-01T09:00:00Z",
                   "end": "2026-11-01T10:00:00Z",
                   "developer_minutes": minutes,
                   "harness_minutes": minutes + 1}
            if inner_leg is not None:
                run["inner_leg"] = inner_leg
            saved[f"https://github.com/{REPO}/pull/{index}"] = {
                f"session-{index}.jsonl:{skill}": run}
        (self.stores.run_values_folder / review_runs.RUN_VALUES_FILE_NAME).write_text(
            json.dumps(saved))

    def test_should_count_only_direct_runs_in_a_skill_s_direct_run_count_and_both_minute_percentiles(self):
        self.save_marked_runs(
            "auto-review", [(10, None)] * 5 + [(90, True)] * 3)

        self.run_backfill(self.readers([]))

        self.assertEqual(
            {"direct_runs": 5, "p90_developer_minutes": 10,
             "p90_harness_minutes": 11},
            self.read_baseline()["skills"]["auto-review"])

    def test_should_count_a_run_saved_before_the_inner_leg_mark_existed_as_direct(self):
        self.save_marked_runs(
            "auto-review", [(10, None), (20, None), (90, True)])

        self.run_backfill(self.readers([]))

        self.assertEqual(
            2, self.read_baseline()["skills"]["auto-review"]["direct_runs"])

    def test_should_fill_each_PR_record_s_min_author_date_and_the_oldest_transcript_s_date_from_the_stores(self):
        early_url = f"https://github.com/{REPO}/pull/31"
        on_date_url = f"https://github.com/{REPO}/pull/32"
        early_id, on_date_id = "3f9a1c2b4d5e", "7b8c9d0e1f2a"
        counts = {
            early_id: {"escapes": 0, "merged_at": "2026-10-30T12:00:00Z",
                       "min_author_at": "2026-10-17T08:00:00Z"},
            on_date_id: {"escapes": 0, "merged_at": "2026-10-30T12:00:00Z",
                         "min_author_at": "2026-10-20T00:00:00Z"}}
        self.stores.counts_path.write_text(json.dumps(counts))
        (self.stores.pointers_folder / "pointers.jsonl").write_text(
            "".join(json.dumps({"id": pr_id, "pr_url": url}) + "\n"
                    for pr_id, url in ((early_id, early_url), (on_date_id, on_date_url))))
        run = {"skill": "auto-review", "start": "2026-10-22T09:00:00Z",
               "end": capture.parse_ts("2026-10-22T10:00:00Z"),
               "developer_minutes": 12,
               "harness_minutes": HARNESS_MINUTES}
        (self.stores.run_values_folder / review_runs.RUN_VALUES_FILE_NAME).write_text(
            json.dumps({url: {"session-1.jsonl:auto-review": run}
                        for url in (early_url, on_date_url)}))
        review_baseline.write_baseline(
            self.baseline_path, oldest_date="2026-10-20",
            skills=review_baseline.skill_baselines({}, capture.REVIEW_SKILLS, backfill.p90_minutes))

        inputs, text = self.render()

        early_block = text.split(f"PR {early_url}")[1].split("\nPR ")[0]
        on_date_block = text.split(f"PR {on_date_url}")[1].split("\nPR ")[0]
        self.assertEqual("2026-10-20", inputs.gaps.oldest_transcript)
        for measure in ("developer minutes", "harness minutes", "money"):
            self.assertIn(f"{measure} unavailable", early_block)
        self.assertIn("developer minutes 12", on_date_block)
        self.assertIn(f"harness minutes {HARNESS_MINUTES}", on_date_block)


if __name__ == "__main__":
    unittest.main()
