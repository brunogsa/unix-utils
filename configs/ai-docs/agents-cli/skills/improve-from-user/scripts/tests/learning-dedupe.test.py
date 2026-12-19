"""Tests for the learnings the queue lists from the records the
capture writes for an escaped comment and for a CI failure.

Every store is a fixture under pytest's tmp_path, filled
through learning_store.append_record with the exact record
shapes the capture and the injected-defect settling produce.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parent.parent
SHARED_SCRIPTS = SKILL_SCRIPTS.parents[3] / "scripts"
sys.path.insert(0, str(SHARED_SCRIPTS))
sys.path.insert(0, str(SKILL_SCRIPTS))
learning_store = importlib.import_module("learning_store")
learning_sources = importlib.import_module("learning_sources")
learning_dedupe = importlib.import_module("learning_dedupe")

CAPTURED_AT = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
PR_URL = "https://github.com/acme/orders/pull/418"
CI_PR_URL = "https://github.com/acme/orders/pull/420"
OTHER_PR_URL = "https://github.com/acme/orders/pull/419"


def append(folder, record):
    learning_store.append_record(
        folder, {"captured_at": "2026-12-02T09:30:00Z", **record},
        now=CAPTURED_AT)


def test_latest_finding_without_proof_key_does_not_inherit_older_feedback():
    older = {"finding_id": "gh:acme/orders:5501", "catch_position": 1,
             "captured_at": "2026-12-02T09:30:00Z", "feedback_text": "Which caller?"}
    latest = {"finding_id": older["finding_id"], "catch_position": 1,
              "captured_at": "2026-12-03T09:30:00Z"}
    assert learning_dedupe.merge_learnings([older, latest]) == {
        "queued": [latest], "not_queued": [older],
    }


def test_feedback_record_keeps_absent_optional_fields_absent():
    feedback = {"proof_key": ["gh:acme/orders:5501", 1], "feedback_text": "Which caller?"}
    assert learning_dedupe.merge_learnings([feedback])["queued"] == [feedback]


def test_escape_record_inherits_the_human_feedback_identity_answer_and_note():
    key = ["gh:acme/orders:5501", 1]
    feedback = {"proof_key": key, "captured_at": "2026-12-02T09:30:00Z",
                "finding_id": "gh:acme/orders:5501", "feedback_text": "Which caller?",
                "original_finding": "Retry can resend an order.", "answer": "Checkout calls it.",
                "note": "Check retry idempotency."}
    escape = {"proof_key": key, "captured_at": "2026-12-03T09:30:00Z"}
    assert learning_dedupe.merge_learnings([feedback, escape])["queued"] == [
        {**feedback, "captured_at": escape["captured_at"]},
    ]


def test_distinct_human_marks_of_one_review_thread_remain_separate_after_escape_capture(tmp_path):
    thread = ["gh:example/demo:88", 1]
    base = {"proof_key": thread, "finding_id": "gh:example/demo:88",
            "outcome": "SKIPPED", "raised_by": "teammate", "pr": PR_URL}
    for text in ("AI? Which caller?", "AI: Covered elsewhere", "AI: Covered elsewhere"):
        append(tmp_path, {**base, "developer_note": text, "feedback_text": text,
                          "original_finding": "Check the retry."})
    append(tmp_path, {"proof_key": thread, "comment": "Check the retry.", "pr_url": PR_URL})
    learnings, unreadable = learning_sources.list_learnings(tmp_path, pr=PR_URL)
    assert not unreadable
    merged = learning_dedupe.merge_learnings(learnings)
    assert [item["feedback_text"] for item in merged["queued"]] == [
        "AI? Which caller?", "AI: Covered elsewhere"]
    assert all(item["original_finding"] == "Check the retry." for item in merged["queued"])
    assert len(merged["not_queued"]) == 2


def test_should_list_one_human_source_learning_carrying_the_teammates_words_for_the_pr_when_a_teammates_comment_escaped_the_review(
        tmp_path):
    comment = "this retry resends the order when the vendor already took it"
    append(tmp_path, {
        "proof_key": ["gh:acme/orders:5501", 1], "comment": comment,
        "pr_url": PR_URL, "merged_sha": "9f2c1ab7"})
    append(tmp_path, {
        "proof_key": ["gh:acme/orders:5502", 1],
        "comment": "rename this variable", "pr_url": OTHER_PR_URL,
        "merged_sha": "77d0e3c1"})

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["source"], each["note"], each["pr"],
             each["proof_key"]) for each in learnings] == [
        ("human", comment, PR_URL, ["gh:acme/orders:5501", 1])]


def test_should_list_a_learning_with_source_ci_for_the_pr_when_a_behavior_changing_ci_failure_is_charged_to_an_agent_written_commit(
        tmp_path):
    append(tmp_path, {
        "failure": "orders-creation-retry resends a 409 as a new order",
        "pr_url": CI_PR_URL, "failing_sha": "c41e8d02",
        "check_run_ids": [9418273650], "skills": ["implement"]})
    append(tmp_path, {
        "failure": "unrelated failure", "pr_url": OTHER_PR_URL,
        "failing_sha": "0be19a33", "check_run_ids": [9418273777],
        "skills": ["implement"]})

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=CI_PR_URL)

    assert [(each["source"], each["note"], each["pr"])
            for each in learnings] == [
        ("CI", "orders-creation-retry resends a 409 as a new order",
         CI_PR_URL)]


def test_should_yield_one_learning_from_the_latest_record_and_list_the_older_record_as_not_queued_when_a_skipped_finding_is_reopened_and_then_applied(
        tmp_path):
    finding_id = "order-service/retry.ts:41 missing null check"
    append(tmp_path, {
        "finding_id": finding_id, "outcome": "SKIPPED",
        "raised_by": "pr-review", "severity": "Important",
        "pr": PR_URL, "developer_note": "not in this PR",
        "captured_at": "2026-12-01T10:00:00Z"})
    append(tmp_path, {
        "finding_id": finding_id, "outcome": "APPLIED",
        "raised_by": "pr-review", "severity": "Important",
        "pr": PR_URL, "developer_note": "AI: fix it after all",
        "supersedes": {"finding_id": finding_id,
                       "captured_at": "2026-12-01T10:00:00Z"},
        "captured_at": "2026-12-02T09:00:00Z"},
        )

    merged = learning_dedupe.merge_learnings(
        learning_sources.list_learnings(tmp_path, pr=PR_URL)[0])

    assert [(each["outcome"], each["note"])
            for each in merged["queued"]] == [
        ("APPLIED", "AI: fix it after all")]
    assert [(each["outcome"], each["note"])
            for each in merged["not_queued"]] == [
        ("SKIPPED", "not in this PR")]


def test_should_list_the_escape_next_to_the_earlier_outcome_and_write_nothing_to_the_store_when_an_escape_arrives_after_its_comments_learning_was_decided(
        tmp_path):
    comment = "this retry resends the order when the vendor already took it"
    append(tmp_path, {
        "finding_id": "gh:acme/orders:5501", "catch_position": 1,
        "outcome": "APPLIED", "learning_outcome": "APPLIED",
        "raised_by": "marta-souza", "pr": PR_URL,
        "captured_at": "2026-12-01T10:00:00Z"})
    append(tmp_path, {
        "proof_key": ["gh:acme/orders:5501", 1], "comment": comment,
        "pr_url": PR_URL, "merged_sha": "9f2c1ab7",
        "captured_at": "2026-12-03T10:00:00Z"})
    store_before = {each.name: each.read_bytes()
                    for each in tmp_path.iterdir()}

    merged = learning_dedupe.merge_learnings(
        learning_sources.list_learnings(tmp_path, pr=PR_URL)[0])

    assert [(each["source"], each["note"], each["earlier_outcome"],
             each["covered_mark"], each["covered_written"])
            for each in merged["queued"]] == [
        ("human", comment, "APPLIED", "covered by APPLIED", False)]
    store_after = {each.name: each.read_bytes()
                   for each in tmp_path.iterdir()}
    assert store_after == store_before


def test_should_count_them_as_one_learning_when_the_learning_store_holds_records_with_an_equal_proof_key(
        tmp_path):
    comment_id = "gh:acme/orders:2001"
    for captured_at, position, words in (
            ("2026-12-01T10:00:00Z", 1, "retry resends the order"),
            ("2026-12-02T10:00:00Z", 1, "retry resends the order twice"),
            ("2026-12-02T11:00:00Z", 2, "the total ignores the discount")):
        append(tmp_path, {
            "proof_key": [comment_id, position], "comment": words,
            "pr_url": PR_URL, "merged_sha": "9f2c1ab7",
            "captured_at": captured_at})

    merged = learning_dedupe.merge_learnings(
        learning_sources.list_learnings(tmp_path, pr=PR_URL)[0])

    assert sorted((each["proof_key"], each["note"])
                  for each in merged["queued"]) == [
        ([comment_id, 1], "retry resends the order twice"),
        ([comment_id, 2], "the total ignores the discount")]
    assert [each["note"] for each in merged["not_queued"]] == [
        "retry resends the order"]


def append_unplanned_test(folder, written_by, title, captured_at):
    path = "src/order/total.test.ts"
    append(folder, {
        "kind": "unplanned_test",
        "finding_id": f"unplanned-test:{path}::{title}",
        "catch_position": "unplanned-test", "test_path": path,
        "test_title": title, "target_phases": ["to-spec", "to-plan"],
        "written_by": written_by, "captured_at": captured_at})


def test_should_present_2_learnings_one_per_test_path_and_title_when_implement_and_test_sdd_each_wrote_a_record_for_one_test_and_test_sdd_wrote_a_third_for_another_title(
        tmp_path):
    zero_title = "rounds a zero-quantity line to 0"
    negative_title = "rounds a negative line to 0"
    append_unplanned_test(
        tmp_path, "implement", zero_title, "2026-12-01T10:00:00Z")
    append_unplanned_test(
        tmp_path, "test-sdd", zero_title, "2026-12-01T11:00:00Z")
    append_unplanned_test(
        tmp_path, "test-sdd", negative_title, "2026-12-01T11:00:00Z")

    merged = learning_dedupe.merge_learnings(
        learning_sources.list_learnings(tmp_path)[0])

    assert sorted((each["test_path"], each["test_title"])
                  for each in merged["queued"]) == [
        ("src/order/total.test.ts", negative_title),
        ("src/order/total.test.ts", zero_title)]
    assert len(merged["not_queued"]) == 1


def test_should_list_one_learning_for_the_finding_when_an_address_run_re_runs_over_a_finding_whose_record_already_exists(
        tmp_path):
    finding_id = "order-service/retry.ts:41 missing null check"
    for captured_at in ("2026-12-01T10:00:00Z", "2026-12-01T10:20:00Z"):
        append(tmp_path, {
            "finding_id": finding_id, "outcome": "APPLIED",
            "raised_by": "pr-review", "severity": "Important",
            "pr": PR_URL, "developer_note": "AI: add the check",
            "written_by": "address-verdicts", "captured_at": captured_at})

    merged = learning_dedupe.merge_learnings(
        learning_sources.list_learnings(tmp_path, pr=PR_URL)[0])

    assert [(each["finding_id"], each["captured_at"])
            for each in merged["queued"]] == [
        (finding_id, "2026-12-01T10:20:00Z")]
    assert len(merged["not_queued"]) == 1


def test_should_propose_the_escape_afresh_and_never_mark_it_covered_by_no_change_when_its_earlier_learning_closed_as_a_one_off(
        tmp_path):
    one_off = "no change, because one-off: the vendor sent a bad payload"
    append(tmp_path, {
        "finding_id": "gh:acme/orders:5501", "catch_position": 1,
        "outcome": "SKIPPED", "learning_outcome": one_off,
        "raised_by": "marta-souza", "pr": PR_URL,
        "developer_note": "vendor quirk",
        "captured_at": "2026-12-01T10:00:00Z"})
    append(tmp_path, {
        "proof_key": ["gh:acme/orders:5501", 1],
        "comment": "this retry resends the order",
        "pr_url": PR_URL, "merged_sha": "9f2c1ab7",
        "captured_at": "2026-12-03T10:00:00Z"})

    merged = learning_dedupe.merge_learnings(
        learning_sources.list_learnings(tmp_path, pr=PR_URL)[0])

    assert len(merged["queued"]) == 1
    assert "covered_mark" not in merged["queued"][0]
    assert "covered_written" not in merged["queued"][0]


def test_should_queue_both_ci_failures_when_two_checks_failed_on_one_pr_and_no_record_names_a_finding(
        tmp_path):
    for check_run_id, failure in (
            (9418273650, "orders-creation-retry resends a 409"),
            (9418273651, "invoice-total drops the discount")):
        append(tmp_path, {
            "failure": failure, "pr_url": CI_PR_URL,
            "failing_sha": "c41e8d02",
            "check_run_ids": [check_run_id], "skills": ["implement"]})

    merged = learning_dedupe.merge_learnings(
        learning_sources.list_learnings(tmp_path, pr=CI_PR_URL)[0])

    assert sorted(each["note"] for each in merged["queued"]) == [
        "invoice-total drops the discount",
        "orders-creation-retry resends a 409"]
    assert merged["not_queued"] == []


def test_should_count_a_pr_comments_outcome_and_the_escape_of_the_same_thread_as_one_learning(
        tmp_path):
    thread_key = ["gh:owner-a/repo-a:7301", 1]
    comment = "this retry resends the order when the vendor took it"
    append(tmp_path, {
        "finding_id": "gh:owner-a/repo-a:7301", "proof_key": thread_key,
        "outcome": "APPLIED", "learning_outcome": "APPLIED",
        "raised_by": "marta-souza", "pr": PR_URL,
        "captured_at": "2026-12-01T10:00:00Z"})
    append(tmp_path, {
        "proof_key": thread_key, "comment": comment, "pr_url": PR_URL,
        "merged_sha": "9f2c1ab7",
        "captured_at": "2026-12-03T10:00:00Z"})

    merged = learning_dedupe.merge_learnings(
        learning_sources.list_learnings(tmp_path, pr=PR_URL)[0])

    assert [(each["proof_key"], each["note"])
            for each in merged["queued"]] == [(thread_key, comment)]
    assert len(merged["queued"]) + len(merged["not_queued"]) == 2

