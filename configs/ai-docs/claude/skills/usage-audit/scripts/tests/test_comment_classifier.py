#!/usr/bin/env python3
"""Tests for comment_classifier.py - how one merged PR's comment
pages go to one headless agent call and come back with each
comment's judged fields filled.

Fixtures: plain comment dicts and a replaced
claude_cli.call_claude; nothing here starts the real claude
binary or reads ~/.claude.

Usage:
  ./run-tests.py <path to this file>
"""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

comment_classifier = __import__("comment_classifier")
review_session_catches = __import__("review_session_catches")

DEFAULT_SCRATCH_FOLDER = comment_classifier.SCRATCH_FOLDER
PR = {"url": "https://github.com/acme/shop/pull/412", "number": 412}
JUDGED = review_session_catches.JUDGED_FIELDS


def comment(number, body):
    return {
        "id": number,
        "url": f"https://github.com/acme/shop/pull/412#discussion_r{number}",
        "body": body,
        "path": "src/queue/worker.py",
        "cited_line": "    return retries",
        "in_reply_to_id": None,
        "changes_behavior": None,
        "names_stated_requirement": None,
        "asks_new_requirement": None,
        "matches_ai_finding": None,
    }


def judgment(comment_, **fields):
    return {"url": comment_["url"], **fields}


def judged_values(comment_):
    return {name: comment_[name] for name in JUDGED}


class ClassifierCase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name) / "classifier-scratch"
        scratch_patch = mock.patch.object(
            comment_classifier, "SCRATCH_FOLDER", self.scratch)
        scratch_patch.start()
        self.addCleanup(scratch_patch.stop)

    def classify_with_reply(self, pages, reply):
        """Run the classifier with call_claude answering reply
        (a string, or an exception to raise)."""
        side_effect = reply if isinstance(reply, Exception) else None
        return_value = None if side_effect else reply
        with mock.patch.object(
                comment_classifier.claude_cli, "call_claude",
                side_effect=side_effect, return_value=return_value) as call:
            result = comment_classifier.classify_comments(pr=PR, pages=pages)
        self.call = call
        return result


class TestFillJudgedFields(ClassifierCase):
    def test_should_fill_the_four_judged_fields_of_each_comment_from_the_headless_agents_reply(self):
        first = comment(901, "This drops the retry when the queue is empty.")
        second = comment(902, "Please rename this variable.")
        third = comment(903, "The spec says invoices round up.")
        reply = json.dumps({"comments": [
            judgment(first, changes_behavior=True,
                     names_stated_requirement=False,
                     asks_new_requirement=False, matches_ai_finding=True),
            judgment(second, changes_behavior=False,
                     names_stated_requirement=False,
                     asks_new_requirement=False, matches_ai_finding=False),
            judgment(third, changes_behavior=False,
                     names_stated_requirement=True,
                     asks_new_requirement=False, matches_ai_finding=False),
        ]})

        pages = self.classify_with_reply([[first, second], [third]], reply)

        self.assertEqual(
            [[judged_values(c) for c in page] for page in pages],
            [[{"changes_behavior": True, "names_stated_requirement": False,
               "asks_new_requirement": False, "matches_ai_finding": True},
              {"changes_behavior": False, "names_stated_requirement": False,
               "asks_new_requirement": False, "matches_ai_finding": False}],
             [{"changes_behavior": False, "names_stated_requirement": True,
               "asks_new_requirement": False, "matches_ai_finding": False}]])

    def test_should_send_one_call_per_pr_with_the_default_model_300_second_timeout_tools_off_and_the_scratch_folder(self):
        first = comment(901, "This drops the retry when the queue is empty.")
        second = comment(903, "The spec says invoices round up.")

        self.classify_with_reply([[first], [second]], json.dumps({"comments": []}))

        self.call.assert_called_once()
        args, kwargs = self.call.call_args
        prompt = args[0] if args else kwargs["prompt"]
        self.assertIn("This drops the retry when the queue is empty.", prompt)
        self.assertIn("The spec says invoices round up.", prompt)
        self.assertEqual(
            {key: kwargs[key] for key in
             ("model", "timeout", "extra_args", "cwd")},
            {"model": None, "timeout": 300,
             "extra_args": ("--tools", "", "--strict-mcp-config",
                            "--setting-sources", "user"),
             "cwd": str(self.scratch)})
        self.assertTrue(self.scratch.is_dir())

    def test_should_leave_a_field_undecided_when_the_reply_gives_null_or_omits_the_comment(self):
        decided = comment(901, "This drops the retry when the queue is empty.")
        half_decided = comment(902, "Is this the intended rounding?")
        unanswered = comment(903, "Looks odd.")
        reply = json.dumps({"comments": [
            judgment(decided, changes_behavior=True,
                     names_stated_requirement=False,
                     asks_new_requirement=False, matches_ai_finding=False),
            judgment(half_decided, changes_behavior=None,
                     names_stated_requirement=False,
                     asks_new_requirement="maybe"),
        ]})

        pages = self.classify_with_reply(
            [[decided, half_decided, unanswered]], reply)

        self.assertEqual(
            [judged_values(c) for c in pages[0]],
            [{"changes_behavior": True, "names_stated_requirement": False,
              "asks_new_requirement": False, "matches_ai_finding": False},
             {"changes_behavior": None, "names_stated_requirement": False,
              "asks_new_requirement": None, "matches_ai_finding": None},
             {name: None for name in JUDGED}])

    def test_should_keep_a_page_that_failed_to_load_as_failed(self):
        loaded = comment(901, "This drops the retry when the queue is empty.")
        reply = json.dumps({"comments": [judgment(
            loaded, changes_behavior=True, names_stated_requirement=False,
            asks_new_requirement=False, matches_ai_finding=False)]})

        pages = self.classify_with_reply([None, [loaded]], reply)

        self.assertIsNone(pages[0])
        self.assertTrue(pages[1][0]["changes_behavior"])


BOT_SUMMARY_LINE = "| src/queue/worker.py | 12 | 3 | coverage 81.4% |\n"


def bot_summary(length):
    """A bot-style summary body of exactly length characters."""
    repeated = BOT_SUMMARY_LINE * (length // len(BOT_SUMMARY_LINE) + 1)
    return repeated[:length]


class TestPromptBodyCap(ClassifierCase):
    def shown_bodies(self, pages):
        """The comment bodies the prompt shows."""
        self.classify_with_reply(pages, json.dumps({"comments": []}))
        prompt = self.call.call_args.args[0]
        shown = json.loads(prompt[len(comment_classifier.PROMPT_INTRO):])
        return [entry["body"] for entry in shown]

    def test_should_send_only_the_opening_of_a_body_over_the_cap_followed_by_how_many_characters_were_cut(self):
        cap = comment_classifier.MAX_BODY_CHARS
        body = bot_summary(cap + 1234)

        bodies = self.shown_bodies([[comment(901, body)]])

        self.assertEqual(
            bodies, [body[:cap] + "\n[... truncated, 1234 more characters]"])

    def test_should_send_a_body_exactly_at_the_cap_unchanged(self):
        body = bot_summary(comment_classifier.MAX_BODY_CHARS)

        bodies = self.shown_bodies([[comment(901, body)]])

        self.assertEqual(bodies, [body])

    def test_should_send_a_comment_with_no_body_as_an_empty_body(self):
        bodies = self.shown_bodies([[comment(901, None)]])

        self.assertEqual(bodies, [None])

    def test_should_return_each_classified_comment_with_its_full_body_even_when_the_prompt_cut_it(self):
        body = bot_summary(comment_classifier.MAX_BODY_CHARS + 1234)

        pages = self.classify_with_reply(
            [[comment(901, body)]], json.dumps({"comments": []}))

        self.assertEqual(pages[0][0]["body"], body)


class TestUnclassifiedPr(ClassifierCase):
    def test_should_return_the_pr_as_unclassified_when_the_agent_call_times_out(self):
        timeout = subprocess.TimeoutExpired(cmd="claude", timeout=300)

        result = self.classify_with_reply(
            [[comment(901, "This drops the retry.")]], timeout)

        self.assertIsNone(result)

    def test_should_return_the_pr_as_unclassified_when_the_call_exits_non_zero(self):
        failure = RuntimeError("claude -p exited 1\nstderr: rate limited")

        result = self.classify_with_reply(
            [[comment(901, "This drops the retry.")]], failure)

        self.assertIsNone(result)

    def test_should_return_the_pr_as_unclassified_when_the_reply_is_not_the_expected_json(self):
        result = self.classify_with_reply(
            [[comment(901, "This drops the retry.")]], "Sorry, I cannot do that.")

        self.assertIsNone(result)

    def test_should_return_the_pr_as_unclassified_when_the_reply_is_broken_json(self):
        result = self.classify_with_reply(
            [[comment(901, "This drops the retry.")]], '{"comments": [')

        self.assertIsNone(result)

    def test_should_return_the_pr_as_unclassified_when_the_reply_object_has_no_comments_list(self):
        result = self.classify_with_reply(
            [[comment(901, "This drops the retry.")]], '{"answers": []}')

        self.assertIsNone(result)


class TestWrappedReply(ClassifierCase):
    def test_should_read_the_judgments_of_a_json_reply_wrapped_in_prose_and_a_code_fence(self):
        first = comment(901, "This drops the retry when the queue is empty.")
        fence = "`" * 3
        body = json.dumps({"comments": [judgment(first, changes_behavior=True)]})

        pages = self.classify_with_reply(
            [[first]], f"Here you go:\n{fence}json\n{body}\n{fence}")

        self.assertTrue(pages[0][0]["changes_behavior"])


class TestPrivateScratchFolder(ClassifierCase):
    PAGES = [[comment(901, "This drops the retry.")]]
    REPLY = json.dumps({"comments": []})

    def test_should_keep_the_scratch_folder_under_the_users_own_cache_folder(self):
        self.assertEqual(
            DEFAULT_SCRATCH_FOLDER,
            Path.home() / ".cache" / "usage-audit" / "comment-classifier")

    def test_should_create_the_scratch_folder_readable_only_by_its_owner(self):
        self.classify_with_reply(self.PAGES, self.REPLY)

        self.assertEqual(stat.S_IMODE(self.scratch.stat().st_mode), 0o700)

    def test_should_leave_the_pr_unclassified_without_a_call_when_the_scratch_folder_is_group_writable(self):
        self.scratch.mkdir(mode=0o700)
        os.chmod(self.scratch, 0o770)

        result = self.classify_with_reply(self.PAGES, self.REPLY)

        self.assertIsNone(result)
        self.call.assert_not_called()

    def test_should_leave_the_pr_unclassified_without_a_call_when_the_scratch_folder_is_world_writable(self):
        self.scratch.mkdir(mode=0o700)
        os.chmod(self.scratch, 0o707)

        result = self.classify_with_reply(self.PAGES, self.REPLY)

        self.assertIsNone(result)
        self.call.assert_not_called()

    def test_should_leave_the_pr_unclassified_without_a_call_when_the_scratch_folder_is_a_symlink(self):
        planted = self.scratch.parent / "planted-by-someone-else"
        planted.mkdir(mode=0o700)
        os.symlink(planted, self.scratch)

        result = self.classify_with_reply(self.PAGES, self.REPLY)

        self.assertIsNone(result)
        self.call.assert_not_called()

    def test_should_leave_the_pr_unclassified_without_a_call_when_another_user_owns_the_scratch_folder(self):
        self.scratch.mkdir(mode=0o700)
        other_uid = self.scratch.stat().st_uid + 1

        with mock.patch.object(
                comment_classifier.os, "getuid", return_value=other_uid):
            result = self.classify_with_reply(self.PAGES, self.REPLY)

        self.assertIsNone(result)
        self.call.assert_not_called()

    def test_should_keep_using_a_private_scratch_folder_left_by_an_earlier_call(self):
        self.scratch.mkdir(mode=0o700)

        result = self.classify_with_reply(self.PAGES, self.REPLY)

        self.assertEqual(result, [[comment(901, "This drops the retry.")]])
        self.call.assert_called_once()


if __name__ == "__main__":
    unittest.main()
