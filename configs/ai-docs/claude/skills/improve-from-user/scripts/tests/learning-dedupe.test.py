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

CAPTURED_AT = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
PR_URL = "https://github.com/acme/orders/pull/418"
CI_PR_URL = "https://github.com/acme/orders/pull/420"
OTHER_PR_URL = "https://github.com/acme/orders/pull/419"


def append(folder, record):
    learning_store.append_record(folder, record, now=CAPTURED_AT)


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

    learnings = learning_sources.list_learnings(tmp_path, pr=PR_URL)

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

    learnings = learning_sources.list_learnings(tmp_path, pr=CI_PR_URL)

    assert [(each["source"], each["note"], each["pr"])
            for each in learnings] == [
        ("CI", "orders-creation-retry resends a 409 as a new order",
         CI_PR_URL)]
