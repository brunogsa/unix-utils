"""Blackbox CLI tests for check-auto-solve-fetch-candidates.py.

The address-pr-comments auto-solve fetch pass writes the PR's
review threads to gql.json and the threads the judge must rule
to candidates.json. The check recomputes the candidate threads
from gql.json and names each one candidates.json gets wrong.

Fixtures: each test writes a throwaway gql.json and
candidates.json under tmp_path. The four-thread fixture keeps
the shape of a real run's under-report - four unresolved bot
threads and an empty candidates.json - with neutral values.

Usage:
  ./run-tests.py <this file>
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-auto-solve-fetch-candidates.py"

ME = "octo-author"
BOT = "review-bot"
TEAMMATE = "carol"

RETRY_THREAD = "PRRT_kwDOAbc001"
NAMING_THREAD = "PRRT_kwDOAbc002"
CACHE_THREAD = "PRRT_kwDOAbc003"
STATUS_THREAD = "PRRT_kwDOAbc004"

FOUR_BOT_THREADS = [RETRY_THREAD, NAMING_THREAD, CACHE_THREAD, STATUS_THREAD]

BOT_REVIEW_TIME = "2026-01-05T10:00:00Z"
ME_REPLY_TIME = "2026-01-05T11:30:00Z"
BOT_FOLLOW_UP_TIME = "2026-01-05T12:15:00Z"

CART_PATH = "src/widgets/cart.py"
CLIENT_PATH = "src/widgets/client.py"
DOCS_PATH = "docs/widgets/caching.md"

# The line every address-pr-comments reply ends with
# (skills/address-pr-comments/references/reply-patterns.md).
SKILL_SIGNATURE = "_via Claude Code (`address-pr-comments`)_"

# The line every --auto-solve reply ends with
# (skills/address-pr-comments/references/auto-solve-judge.md).
AUTO_SOLVE_SIGNATURE = "_via Claude Code (`address-pr-comments --auto-solve`, juiz automático)_"


def _comment(author, body="Should this retry on a timeout?", created_at=BOT_REVIEW_TIME,
             path=CART_PATH):
    return {
        "databaseId": 1234567,
        "author": None if author is None else {"login": author},
        "createdAt": created_at,
        "body": body,
        "path": path,
        "line": 42,
        "url": "https://github.com/acme/widgets/pull/7#discussion_r1234567",
        "diffHunk": "@@ -40,3 +40,4 @@\n+    response = client.get(url)",
    }


def _thread(thread_id, comments=None, is_resolved=False):
    return {
        "id": thread_id,
        "isResolved": is_resolved,
        "comments": {"nodes": [_comment(BOT)] if comments is None else comments},
    }


def _skill_replied_thread(signature=SKILL_SIGNATURE):
    # The bot spoke after the signed reply, so "latest is mine"
    # cannot be what leaves the thread out.
    return [
        _comment(BOT),
        _comment(ME, body=f"Retries once on a timeout now.\n\n{signature}",
                 created_at=ME_REPLY_TIME),
        _comment(BOT, body="Thanks, looks right.", created_at=BOT_FOLLOW_UP_TIME),
    ]


def _four_bot_threads():
    return [_thread(thread_id) for thread_id in FOUR_BOT_THREADS]


def _gql(threads):
    return {"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": threads}}}}}


def _candidate(thread_id):
    return {"thread_id": thread_id, "path": CART_PATH, "line": 42, "comments": []}


def _run(tmp_path, threads, candidate_ids, *filters):
    gql_path = tmp_path / "gql.json"
    gql_path.write_text(json.dumps(_gql(threads)), encoding="utf-8")
    candidates_path = tmp_path / "candidates.json"
    candidates_path.write_text(
        json.dumps([_candidate(thread_id) for thread_id in candidate_ids]), encoding="utf-8"
    )
    return _run_files(gql_path, candidates_path, *filters)


def _run_files(gql_path, candidates_path, *filters):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--threads", str(gql_path),
         "--candidates", str(candidates_path), "--me", ME, *filters],
        capture_output=True, text=True,
    )


class TestFetchPassReport:
    def test_should_fail_naming_each_unresolved_bot_thread_when_the_candidates_list_is_empty(
        self, tmp_path
    ):
        completed = _run(tmp_path, _four_bot_threads(), [])

        assert completed.returncode == 1
        assert sorted(completed.stdout.splitlines()) == sorted(
            f"{thread_id}: missing from candidates" for thread_id in FOUR_BOT_THREADS
        )

    def test_should_pass_when_the_candidates_hold_every_unresolved_bot_thread(self, tmp_path):
        completed = _run(tmp_path, _four_bot_threads(), FOUR_BOT_THREADS)

        assert completed.returncode == 0, completed.stdout + completed.stderr
        assert completed.stdout == ""

    def test_should_fail_naming_a_candidate_the_rules_leave_out(self, tmp_path):
        threads = [*_four_bot_threads()[:3], _thread(STATUS_THREAD, _skill_replied_thread(),
                                                     is_resolved=True)]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS)

        assert completed.returncode == 1
        assert completed.stdout.splitlines() == [f"{STATUS_THREAD}: not a candidate"]


class TestThreadsLeftOut:
    def test_should_leave_out_a_thread_whose_latest_comment_is_mine(self, tmp_path):
        threads = [
            *_four_bot_threads()[:3],
            _thread(STATUS_THREAD, [
                _comment(BOT),
                _comment(ME, body="Done, it retries once now.", created_at=ME_REPLY_TIME),
            ]),
        ]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS[:3])

        assert completed.returncode == 0, completed.stdout + completed.stderr

    def test_should_keep_a_thread_the_bot_answered_after_my_unmarked_reply(self, tmp_path):
        threads = [
            *_four_bot_threads()[:3],
            _thread(STATUS_THREAD, [
                _comment(BOT),
                _comment(ME, body="Not sure this applies here.", created_at=ME_REPLY_TIME),
                _comment(BOT, body="It does, the client never retries.",
                         created_at=BOT_FOLLOW_UP_TIME),
            ]),
        ]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS)

        assert completed.returncode == 0, completed.stdout + completed.stderr

    # My marker wins over the judge, so the thread is mine to
    # address even when the bot spoke last. A marker is the
    # first token of a line, list markers skipped, any case.
    @pytest.mark.parametrize("note", [
        "AI! retry the cart fetch once",
        "ai? does the client retry already",
        "Thanks.\n- AI: rename the helper",
        "1. AI!retry once",
    ])
    def test_should_leave_out_a_thread_holding_my_marked_note(self, tmp_path, note):
        threads = [
            *_four_bot_threads()[:3],
            _thread(STATUS_THREAD, [
                _comment(BOT),
                _comment(ME, body=note, created_at=ME_REPLY_TIME),
                _comment(BOT, body="Noted.", created_at=BOT_FOLLOW_UP_TIME),
            ]),
        ]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS[:3])

        assert completed.returncode == 0, completed.stdout + completed.stderr

    # Each note opens with "AI" but is no marker: a word that
    # starts with it, a marker word mid-sentence, the colon-less
    # legacy alias.
    @pytest.mark.parametrize("note", [
        "AI-generated summary looks fine",
        "AIM for one retry",
        "Maybe AI! could do it",
        "AI rename the helper",
    ])
    def test_should_keep_a_thread_whose_note_of_mine_only_resembles_a_marker(
        self, tmp_path, note
    ):
        threads = [
            *_four_bot_threads()[:3],
            _thread(STATUS_THREAD, [
                _comment(BOT),
                _comment(ME, body=note, created_at=ME_REPLY_TIME),
                _comment(BOT, body="Noted.", created_at=BOT_FOLLOW_UP_TIME),
            ]),
        ]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS)

        assert completed.returncode == 0, completed.stdout + completed.stderr

    def test_should_keep_a_thread_whose_marker_was_written_by_someone_else(self, tmp_path):
        threads = [
            *_four_bot_threads()[:3],
            _thread(STATUS_THREAD, [_comment(TEAMMATE, body="AI! retry the cart fetch once")]),
        ]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS)

        assert completed.returncode == 0, completed.stdout + completed.stderr

    def test_should_keep_a_thread_whose_latest_comment_lost_its_deleted_author(self, tmp_path):
        threads = [
            *_four_bot_threads()[:3],
            _thread(STATUS_THREAD, [
                _comment(BOT),
                _comment(None, body="Agreed.", created_at=ME_REPLY_TIME),
            ]),
        ]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS)

        assert completed.returncode == 0, completed.stdout + completed.stderr


class TestResolvedThreads:
    # A thread resolved before the skill replied still owes a
    # ruling; only the skill's own signed reply proves a
    # resolved thread was handled.
    def test_should_keep_a_resolved_thread_the_skill_never_replied_to(self, tmp_path):
        threads = [*_four_bot_threads()[:3], _thread(STATUS_THREAD, is_resolved=True)]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS)

        assert completed.returncode == 0, completed.stdout + completed.stderr

    def test_should_leave_out_a_resolved_thread_holding_a_skill_reply(self, tmp_path):
        threads = [
            *_four_bot_threads()[:3],
            _thread(STATUS_THREAD, _skill_replied_thread(), is_resolved=True),
        ]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS[:3])

        assert completed.returncode == 0, completed.stdout + completed.stderr

    def test_should_leave_out_a_resolved_thread_holding_an_auto_solve_reply(self, tmp_path):
        threads = [
            *_four_bot_threads()[:3],
            _thread(STATUS_THREAD, _skill_replied_thread(AUTO_SOLVE_SIGNATURE), is_resolved=True),
        ]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS[:3])

        assert completed.returncode == 0, completed.stdout + completed.stderr

    def test_should_keep_an_unresolved_thread_holding_a_skill_reply(self, tmp_path):
        threads = [*_four_bot_threads()[:3], _thread(STATUS_THREAD, _skill_replied_thread())]

        completed = _run(tmp_path, threads, FOUR_BOT_THREADS)

        assert completed.returncode == 0, completed.stdout + completed.stderr


class TestUserFilters:
    def test_should_keep_only_the_threads_a_by_login_opened(self, tmp_path):
        threads = [
            *_four_bot_threads()[:3],
            _thread(STATUS_THREAD, [
                _comment(TEAMMATE),
                _comment(BOT, body="Agreed.", created_at=BOT_FOLLOW_UP_TIME),
            ]),
        ]

        completed = _run(tmp_path, threads, [STATUS_THREAD], "--by", TEAMMATE, "dave")

        assert completed.returncode == 0, completed.stdout + completed.stderr

    def test_should_keep_only_the_threads_under_an_in_path(self, tmp_path):
        threads = [
            _thread(RETRY_THREAD, [_comment(BOT, path=CART_PATH)]),
            _thread(NAMING_THREAD, [_comment(BOT, path=CLIENT_PATH)]),
            _thread(CACHE_THREAD, [_comment(BOT, path=DOCS_PATH)]),
        ]

        completed = _run(
            tmp_path, threads, [RETRY_THREAD, CACHE_THREAD], "--in", CART_PATH, "docs/widgets"
        )

        assert completed.returncode == 0, completed.stdout + completed.stderr


class TestUnusableInput:
    def test_should_exit_2_naming_the_threads_file_when_it_is_missing(self, tmp_path):
        candidates_path = tmp_path / "candidates.json"
        candidates_path.write_text("[]", encoding="utf-8")

        completed = _run_files(tmp_path / "gql_missing.json", candidates_path)

        assert completed.returncode == 2
        assert "gql_missing.json" in completed.stderr

    def test_should_exit_2_naming_the_threads_file_when_it_holds_no_review_threads(
        self, tmp_path
    ):
        gql_path = tmp_path / "gql_errors-only.json"
        gql_path.write_text(json.dumps({"errors": [{"message": "Bad credentials"}]}),
                            encoding="utf-8")
        candidates_path = tmp_path / "candidates.json"
        candidates_path.write_text("[]", encoding="utf-8")

        completed = _run_files(gql_path, candidates_path)

        assert completed.returncode == 2
        assert "gql_errors-only.json" in completed.stderr

    def test_should_exit_2_naming_the_candidates_file_when_it_is_not_a_thread_list(
        self, tmp_path
    ):
        gql_path = tmp_path / "gql.json"
        gql_path.write_text(json.dumps(_gql(_four_bot_threads())), encoding="utf-8")
        candidates_path = tmp_path / "candidates_object.json"
        candidates_path.write_text(json.dumps({"items": []}), encoding="utf-8")

        completed = _run_files(gql_path, candidates_path)

        assert completed.returncode == 2
        assert "candidates_object.json" in completed.stderr
