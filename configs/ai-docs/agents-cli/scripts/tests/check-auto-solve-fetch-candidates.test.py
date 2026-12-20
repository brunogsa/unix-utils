"""Test thread eligibility and transcript checks."""

import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-auto-solve-fetch-candidates.py"
sys.path.insert(0, str(SCRIPT.parent / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
ME = "octo-author"
REVIEWER = "review-bot"
THREAD_ID = "PRRT_kwDOAbc001"
OTHER_THREAD_ID = "PRRT_kwDOAbc002"
REVIEW_TIME = "2026-01-05T10:00:00Z"
REPLY_TIME = "2026-01-05T11:30:00Z"
FOLLOW_UP_TIME = "2026-01-05T12:15:00Z"
CART_PATH = "src/widgets/cart.py"
CLAUDE_SIGNATURE = "_via Claude Code (`address-pr-comments`)_"
CODEX_AUTO_SIGNATURE = "_via Codex (`address-pr-comments --auto`, juiz automático)_"


def review_comment(
    *, number=1234567, author: str | None = REVIEWER, created_at=REVIEW_TIME,
    body="Should this retry on a timeout?", path=CART_PATH, database_id=True,
):
    return {
        "id": f"PRRC_kwDOAbc{number}",
        "fullDatabaseId": str(number) if database_id else None,
        "author": {"login": author} if author else None,
        "createdAt": created_at,
        "body": body,
        "path": path,
        "url": f"https://github.com/acme/widgets/pull/7#discussion_r{number}",
    }


def connection(nodes, *, has_next_page=False):
    return {"pageInfo": {"hasNextPage": has_next_page, "endCursor": None}, "nodes": nodes}


def thread(*comments, thread_id=THREAD_ID, resolved=False, has_next_page=False):
    if resolved:
        return {"id": thread_id, "isResolved": True}
    return {
        "id": thread_id,
        "isResolved": False,
        "comments": connection(list(comments), has_next_page=has_next_page),
    }


def candidate(thread_id, *comments):
    return {
        "thread_id": thread_id,
        "path": CART_PATH,
        "comments": [
            {
                "id": comment.get("fullDatabaseId") or comment.get("databaseId") or comment["id"],
                "author": comment["author"]["login"] if comment["author"] else None,
                "created_at": comment["createdAt"],
                "url": comment["url"],
                "body": comment["body"],
            }
            for comment in comments
        ],
    }


def query_result(threads, *, has_next_page=False, errors=None):
    raw = {"data": {"repository": {"pullRequest": {
        "reviewThreads": connection(threads, has_next_page=has_next_page),
    }}}}
    if errors is not None:
        raw["errors"] = errors
    return raw


def checker_arguments(tmp_path, raw, candidates, *filters):
    threads_file = tmp_path / "gql.json"
    candidates_file = tmp_path / "candidates.json"
    threads_file.write_text(json.dumps(raw), encoding="utf-8")
    candidates_file.write_text(json.dumps(candidates), encoding="utf-8")
    return ["--threads", str(threads_file), "--candidates", str(candidates_file), "--me", ME, *filters]


def run_checker(tmp_path, threads, candidates, *filters):
    arguments = checker_arguments(tmp_path, query_result(threads), candidates, *filters)
    return run_python_cli(SCRIPT, *arguments)


class TestEligibility:
    def test_reports_each_eligible_thread_missing_from_candidates(self, tmp_path):
        threads = [
            thread(review_comment()),
            thread(review_comment(), thread_id=OTHER_THREAD_ID),
        ]
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *checker_arguments(tmp_path, query_result(threads), [])],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 1
        assert result.stdout.splitlines() == [
            f"{THREAD_ID}: missing from candidates",
            f"{OTHER_THREAD_ID}: missing from candidates",
        ]

    def test_rejects_a_resolved_thread_even_without_a_signed_reply(self, tmp_path):
        result = run_checker(tmp_path, [thread(resolved=True)], [candidate(THREAD_ID)])

        assert result.returncode == 1
        assert result.stdout.splitlines() == [f"{THREAD_ID}: not a candidate"]

    @pytest.mark.parametrize("signature", [CLAUDE_SIGNATURE, CODEX_AUTO_SIGNATURE])
    def test_excludes_a_thread_whose_latest_comment_has_my_skill_signature(self, tmp_path, signature):
        comments = [
            review_comment(),
            review_comment(number=1234568, author=ME, created_at=REPLY_TIME,
                           body=f"Fixed in the client.\n\n{signature}\n"),
        ]
        result = run_checker(tmp_path, [thread(*comments)], [])

        assert result.returncode == 0, result.stdout + result.stderr

    def test_reports_a_signed_question_as_waiting_for_its_author_to_reply(self, tmp_path):
        question = review_comment(
            number=1234568, author=ME, created_at=REPLY_TIME,
            body=f"Posso alterar o limite?\n\n<!-- address-pr-comments: awaiting-author-decision -->\n"
                 f"{CODEX_AUTO_SIGNATURE}",
        )

        result = run_checker(
            tmp_path, [thread(review_comment(), question)], [], "--signed-replies-json",
        )

        assert result.returncode == 0, result.stdout + result.stderr
        assert json.loads(result.stdout) == [{
            "thread_id": THREAD_ID,
            "url": question["url"],
            "state": "awaiting_author_decision",
        }]

    def test_reports_a_signed_answer_needing_only_human_resolution(self, tmp_path):
        answer = review_comment(
            number=1234568, author=ME, created_at=REPLY_TIME,
            body=f"Corrigido no cliente.\n\n<!-- address-pr-comments: final-answer -->\n"
                 f"{CODEX_AUTO_SIGNATURE}",
        )

        result = run_checker(
            tmp_path, [thread(review_comment(), answer)], [], "--signed-replies-json",
        )

        assert result.returncode == 0, result.stdout + result.stderr
        assert json.loads(result.stdout) == [{
            "thread_id": THREAD_ID,
            "url": answer["url"],
            "state": "answered",
        }]

    def test_reports_a_legacy_signed_reply_for_completion_review(self, tmp_path):
        question = review_comment(
            number=1234568, author=ME, created_at=REPLY_TIME,
            body=f"Posso alterar o limite?\n\n{CODEX_AUTO_SIGNATURE}",
        )

        result = run_checker(
            tmp_path, [thread(review_comment(), question)], [], "--signed-replies-json",
        )

        assert result.returncode == 0, result.stdout + result.stderr
        assert json.loads(result.stdout) == [{
            "thread_id": THREAD_ID,
            "url": question["url"],
            "state": "legacy_signed_reply",
        }]

    def test_keeps_a_signed_opening_comment_that_has_received_no_reply(self, tmp_path):
        opening = review_comment(author=ME, body=f"Pode explicar este limite?\n\n{CODEX_AUTO_SIGNATURE}")

        result = run_checker(
            tmp_path, [thread(opening)], [candidate(THREAD_ID, opening)], "--signed-replies-json",
        )

        assert result.returncode == 0, result.stdout + result.stderr
        assert json.loads(result.stdout) == []

    @pytest.mark.parametrize("author", [ME, REVIEWER])
    def test_keeps_all_comments_when_a_follow_up_arrives_after_my_signature(self, tmp_path, author):
        comments = [
            review_comment(),
            review_comment(number=1234568, author=ME, created_at=REPLY_TIME,
                           body=f"Fixed in the client.\n\n{CLAUDE_SIGNATURE}"),
            review_comment(number=1234569, author=author, created_at=FOLLOW_UP_TIME,
                           body="Could we cover two timeouts as well?"),
        ]
        result = run_checker(tmp_path, [thread(*comments)], [candidate(THREAD_ID, *comments)])

        assert result.returncode == 0, result.stdout + result.stderr

    @pytest.mark.parametrize("author,body", [
        (ME, "I will check the retry contract."),
        (ME, "AI!: Add one retry."),
        (ME, "Trace: APPLIED - re: https://github.com/acme/widgets/pull/7#discussion_r1234567"),
        (ME, f"> {CLAUDE_SIGNATURE}"),
        (ME, f"{CLAUDE_SIGNATURE}\n\nMy follow-up needs more context."),
        (ME, CLAUDE_SIGNATURE),
        (REVIEWER, CLAUDE_SIGNATURE),
    ])
    def test_keeps_latest_comments_without_a_matching_signature_from_me(self, tmp_path, author, body):
        comments = [
            review_comment(),
            review_comment(number=1234568, author=author, created_at=REPLY_TIME, body=body),
        ]
        result = run_checker(tmp_path, [thread(*comments)], [candidate(THREAD_ID, *comments)])

        assert result.returncode == 0, result.stdout + result.stderr

    def test_filters_by_the_opening_author_and_file(self, tmp_path):
        opening = review_comment()
        my_reply = review_comment(number=1234568, author=ME, created_at=REPLY_TIME)
        outside = review_comment(path="docs/cart.md")
        threads = [thread(opening, my_reply), thread(outside, thread_id=OTHER_THREAD_ID)]
        result = run_checker(
            tmp_path, threads, [candidate(THREAD_ID, opening, my_reply)],
            "--by", REVIEWER, "--in", "src/widgets/",
        )

        assert result.returncode == 0, result.stdout + result.stderr

    def test_does_not_match_a_reply_author_as_the_opening_author(self, tmp_path):
        opening = review_comment()
        my_reply = review_comment(number=1234568, author=ME, created_at=REPLY_TIME)
        result = run_checker(tmp_path, [thread(opening, my_reply)], [], "--by", ME)

        assert result.returncode == 0, result.stdout + result.stderr


class TestTranscript:
    def test_rejects_a_transcript_that_omits_a_human_reply(self, tmp_path):
        opening = review_comment()
        my_reply = review_comment(number=1234568, author=ME, created_at=REPLY_TIME)
        result = run_checker(tmp_path, [thread(opening, my_reply)], [candidate(THREAD_ID, opening)])

        assert result.returncode == 1
        assert result.stdout.splitlines() == [f"{THREAD_ID}: comments differ from fetched history"]

    def test_rejects_a_transcript_whose_comment_body_was_rewritten(self, tmp_path):
        opening = review_comment()
        revised = review_comment(body="Should this retry three times on a timeout?")
        result = run_checker(tmp_path, [thread(opening)], [candidate(THREAD_ID, revised)])

        assert result.returncode == 1
        assert result.stdout.splitlines() == [f"{THREAD_ID}: comments differ from fetched history"]

    def test_rejects_a_transcript_in_reverse_chronological_order(self, tmp_path):
        opening = review_comment()
        my_reply = review_comment(number=1234568, author=ME, created_at=REPLY_TIME)
        result = run_checker(
            tmp_path, [thread(opening, my_reply)], [candidate(THREAD_ID, my_reply, opening)]
        )

        assert result.returncode == 1
        assert result.stdout.splitlines() == [f"{THREAD_ID}: comments differ from fetched history"]

    def test_accepts_a_graphql_id_when_the_database_id_or_author_is_unavailable(self, tmp_path):
        opening = review_comment(database_id=False, author=None)
        result = run_checker(tmp_path, [thread(opening)], [candidate(THREAD_ID, opening)])

        assert result.returncode == 0, result.stdout + result.stderr

    def test_preserves_a_full_database_id_beyond_the_javascript_safe_integer_range(self, tmp_path):
        opening = review_comment(number=9007199254740993)
        expected = candidate(THREAD_ID, opening)
        expected["comments"][0]["id"] = "9007199254740993"
        result = run_checker(tmp_path, [thread(opening)], [expected])

        assert result.returncode == 0, result.stdout + result.stderr

    def test_accepts_legacy_database_ids_from_saved_raw_data(self, tmp_path):
        opening = review_comment(database_id=False)
        opening["databaseId"] = 1234567
        expected = candidate(THREAD_ID, opening)
        expected["comments"][0]["id"] = 1234567
        result = run_checker(tmp_path, [thread(opening)], [expected])

        assert result.returncode == 0, result.stdout + result.stderr

    def test_rejects_a_candidate_list_with_duplicate_threads(self, tmp_path):
        opening = review_comment()
        item = candidate(THREAD_ID, opening)
        result = run_checker(tmp_path, [thread(opening)], [item, item])

        assert result.returncode == 2
        assert THREAD_ID in result.stderr


class TestIncompleteFetch:
    def test_rejects_unfetched_thread_discovery_pages(self, tmp_path):
        incomplete = query_result([], has_next_page=True)
        result = run_python_cli(SCRIPT, *checker_arguments(tmp_path, incomplete, []))

        assert result.returncode == 2
        assert "thread discovery pages" in result.stderr

    def test_rejects_an_open_thread_with_unfetched_comment_pages(self, tmp_path):
        opening = review_comment()
        result = run_checker(
            tmp_path, [thread(opening, has_next_page=True)], [candidate(THREAD_ID, opening)]
        )

        assert result.returncode == 2
        assert THREAD_ID in result.stderr
        assert "comment pages" in result.stderr

    def test_rejects_partial_graphql_data_with_errors(self, tmp_path):
        partial = query_result([], errors=[{"message": "Query timeout"}])
        result = run_python_cli(SCRIPT, *checker_arguments(tmp_path, partial, []))

        assert result.returncode == 2
        assert "GraphQL errors" in result.stderr
