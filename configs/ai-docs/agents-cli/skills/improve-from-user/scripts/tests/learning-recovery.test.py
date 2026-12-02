"""Tests for the recovery read of /improve-from-user: it settles
every learning whose learning_outcome reads "pending: <PR url>"
from the state of that PR on GitHub.

Every store is a fixture under pytest's tmp_path. GitHub is a
fake runner returning (HTTP status, body) per API path, so no
test calls gh.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import importlib.util
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SKILL_SCRIPTS = Path(__file__).resolve().parent.parent
SHARED_SCRIPTS = SKILL_SCRIPTS.parents[3] / "scripts"
AUDIT_SCRIPTS = SKILL_SCRIPTS.parents[2] / "lib" / "review" / "scripts"
sys.path.insert(0, str(AUDIT_SCRIPTS))
sys.path.insert(0, str(SHARED_SCRIPTS))
sys.path.insert(0, str(SKILL_SCRIPTS))
github_reader = importlib.import_module("github_reader")
learning_store = importlib.import_module("learning_store")
learning_recovery = importlib.import_module("learning_recovery")

NOW = datetime(2026, 12, 5, 9, 30, tzinfo=timezone.utc)
ORDERS_PR_URL = "https://github.com/acme/orders/pull/412"
ORDERS_PR_PATH = "repos/acme/orders/pulls/412"
BILLING_PR_URL = "https://github.com/acme/billing/pull/77"
ORDERS_CHECKOUT = "/work/orders"
BILLING_CHECKOUT = "/work/billing"
CHECKOUT_REMOTES = {ORDERS_CHECKOUT: "acme/orders",
                    BILLING_CHECKOUT: "acme/billing"}


def remote_of(checkout):
    return CHECKOUT_REMOTES.get(checkout)


def no_sleep(_seconds):
    return None


def append_pending(folder, number, captured, *, pr_url=ORDERS_PR_URL,
                   checkout=ORDERS_CHECKOUT):
    record = {
        "proof_key": [f"gh:acme/orders:{number}", 1],
        "comment": f"comment {number}", "pr_url": pr_url,
        "merged_sha": "9f2c1ab7", "repo": checkout,
        "learning_outcome": f"pending: {pr_url}",
        "captured_at": f"{captured:%Y-%m-%dT%H:%M:%SZ}"}
    learning_store.append_record(folder, record, now=captured)


class FakeGitHub:
    """A runner answering each API path with its scripted
    (status, body), or raising the scripted error."""

    def __init__(self, answers):
        self.answers = answers
        self.paths_read = []

    def __call__(self, path):
        self.paths_read.append(path)
        answer = self.answers[path]
        if isinstance(answer, Exception):
            raise answer
        return answer


def settle(folder, runner):
    return learning_recovery.settle_pending_prs(
        folder, runner=runner, resolve_repo=remote_of, sleep=no_sleep,
        now=NOW)


def test_should_write_a_landing_record_dated_at_the_merge_time_for_each_learning_of_a_merged_pr_inside_or_outside_the_window(
        tmp_path):
    append_pending(tmp_path, 1, NOW - timedelta(days=2))
    append_pending(tmp_path, 2, NOW - timedelta(weeks=9))
    github = FakeGitHub({ORDERS_PR_PATH: (200, {
        "state": "closed", "merged_at": "2026-12-03T22:30:00Z"})})

    result = settle(tmp_path, github)

    assert github.paths_read == [ORDERS_PR_PATH]
    assert result["landed"] == [
        {"proof_key": [f"gh:acme/orders:{number}", 1],
         "pr": ORDERS_PR_URL, "learning_outcome": "change landed",
         "landed_at": "2026-12-03T22:30:00Z",
         "captured_at": "2026-12-05T09:30:00Z",
         "written_by": "improve-from-user",
         "developer_note": f"comment {number}"}
        for number in (2, 1)]
    assert result["queued_again"] == []
    assert result["complete"] is True


def test_should_read_a_pending_pr_from_the_repo_its_url_names_not_the_repo_of_the_checkout_that_wrote_the_outcome(
        tmp_path):
    append_pending(tmp_path, 3, NOW - timedelta(days=1),
                   pr_url=BILLING_PR_URL, checkout=ORDERS_CHECKOUT)
    github = FakeGitHub({"repos/acme/billing/pulls/77": (200, {
        "state": "open"})})

    result = settle(tmp_path, github)

    assert github.paths_read == ["repos/acme/billing/pulls/77"]
    assert result["complete"] is True


def test_should_stop_listing_a_learning_as_pending_once_its_landing_record_is_stored_for_an_escaped_comment(
        tmp_path):
    append_pending(tmp_path, 4, NOW - timedelta(days=2))
    github = FakeGitHub({ORDERS_PR_PATH: (200, {
        "state": "closed", "merged_at": "2026-12-03T22:30:00Z"})})

    for record in settle(tmp_path, github)["landed"]:
        learning_store.append_record(tmp_path, record, now=NOW)

    assert learning_recovery.pending_learnings(tmp_path) == ([], [])


def test_should_stop_listing_a_learning_as_pending_once_its_landing_record_is_stored_for_an_ai_finding(
        tmp_path):
    learning_store.append_record(tmp_path, {
        "finding_id": "finding-retry-resend", "raised_by": "quality-gate",
        "severity": "Important", "severity_source": "reviewer",
        "outcome": "APPLIED", "pr_url": ORDERS_PR_URL,
        "repo": ORDERS_CHECKOUT, "written_by": "address-verdicts",
        "learning_outcome": f"pending: {ORDERS_PR_URL}",
        "captured_at": f"{NOW - timedelta(days=2):%Y-%m-%dT%H:%M:%SZ}"},
        now=NOW - timedelta(days=2))
    github = FakeGitHub({ORDERS_PR_PATH: (200, {
        "state": "closed", "merged_at": "2026-12-03T22:30:00Z"})})
    assert len(learning_recovery.pending_learnings(tmp_path)[0]) == 1

    for record in settle(tmp_path, github)["landed"]:
        learning_store.append_record(tmp_path, record, now=NOW)

    assert learning_recovery.pending_learnings(tmp_path) == ([], [])


def test_should_list_the_learnings_of_a_pr_closed_unmerged_as_queued_again_and_write_nothing(
        tmp_path):
    append_pending(tmp_path, 1, NOW - timedelta(days=2))
    store_before = {each.name: each.read_bytes()
                    for each in tmp_path.iterdir()}
    github = FakeGitHub({ORDERS_PR_PATH: (200, {
        "state": "closed", "merged_at": None})})

    result = settle(tmp_path, github)

    assert [each["proof_key"] for each in result["queued_again"]] == [
        ["gh:acme/orders:1", 1]]
    assert result["landed"] == []
    assert result["still_pending"] == []
    assert result["complete"] is True
    assert {each.name: each.read_bytes()
            for each in tmp_path.iterdir()} == store_before


def run_timing_out_twice(command, **kwargs):
    raise subprocess.TimeoutExpired(command, kwargs["timeout"])


def gh_that_times_out_twice(path):
    return github_reader.gh_runner(path, run=run_timing_out_twice)


UNREADABLE_CAUSES = [
    pytest.param((503, {}), "503", id="a 5xx is not retried"),
    pytest.param((403, {}), "403", id="a 403"),
    pytest.param((429, {}), "429", id="a 429 that never clears"),
    pytest.param(
        github_reader.SourceUnreadable(
            "gh could not run: network is unreachable"),
        "network is unreachable", id="a network drop"),
    pytest.param(gh_that_times_out_twice, "timed out",
                 id="a timeout its one retry also hits"),
]


@pytest.mark.parametrize("answer, cause", UNREADABLE_CAUSES)
def test_should_keep_the_learnings_pending_and_fail_completeness_naming_the_pr_and_cause_when_the_pr_state_cannot_be_read(
        tmp_path, answer, cause):
    append_pending(tmp_path, 1, NOW - timedelta(days=2))
    append_pending(tmp_path, 2, NOW - timedelta(weeks=9))
    if callable(answer):
        runner = answer
    else:
        runner = FakeGitHub({ORDERS_PR_PATH: answer})

    result = settle(tmp_path, runner)

    assert len(result["still_pending"]) == 2
    assert result["landed"] == []
    assert result["queued_again"] == []
    assert result["complete"] is False
    assert ORDERS_PR_URL in result["failure"]
    assert cause in result["failure"]


FEATURE_BRANCH = "fix/order-total"
ORDERS_BRANCH_PULLS_PATH = (
    "repos/acme/orders/pulls?head=acme%3Afix%2Forder-total&state=all"
    "&per_page=100&page=1")
ORDERS_BRANCH_PULLS_PAGE_2_PATH = ORDERS_BRANCH_PULLS_PATH.replace(
    "&page=1", "&page=2")
BRANCH_CAPTURED_AT = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)


def append_branch_learning(folder, number, captured, *,
                           branch=FEATURE_BRANCH, captured_at=None):
    record = {
        "proof_key": [f"gh:acme/orders:{number}", 1],
        "developer_note": f"note {number}", "repo": ORDERS_CHECKOUT,
        "branch": branch,
        "captured_at": captured_at or f"{captured:%Y-%m-%dT%H:%M:%SZ}"}
    learning_store.append_record(folder, record, now=captured)


def branch_pr(number, created_at):
    return {"number": number, "created_at": created_at,
            "html_url": f"https://github.com/acme/orders/pull/{number}"}


@pytest.fixture(autouse=True)
def no_rate_limit_wait(monkeypatch):
    """The branch PR list is paged by github_reader, which waits
    GITHUB_RETRY_DELAY_SECONDS between rate-limit retries."""
    monkeypatch.setattr(github_reader, "GITHUB_RETRY_DELAY_SECONDS", 0)


def attach(folder, runner):
    return learning_recovery.attach_branch_prs(
        folder, runner=runner, resolve_repo=remote_of)


def test_should_attach_a_branch_learning_to_the_first_pr_opened_from_that_branch_after_its_capture(
        tmp_path):
    append_branch_learning(tmp_path, 1, BRANCH_CAPTURED_AT)
    github = FakeGitHub({ORDERS_BRANCH_PULLS_PATH: (200, [
        branch_pr(430, "2026-12-04T08:00:00Z"),
        branch_pr(401, "2026-12-01T08:00:00Z"),
        branch_pr(415, "2026-12-03T11:30:00Z")])})

    result = attach(tmp_path, github)

    assert github.paths_read == [ORDERS_BRANCH_PULLS_PATH]
    assert [(each["proof_key"], each["pr"])
            for each in result["attached"]] == [
        (["gh:acme/orders:1", 1],
         "https://github.com/acme/orders/pull/415")]
    assert result["unattached"] == []
    assert result["complete"] is True


@pytest.mark.parametrize("captured_at, earlier, next_opened, later", [
    ("2026-11-30T08:11:43.019Z", "2026-11-30T08:11:43.018999Z",
     "2026-11-30T08:11:43.019001Z", "2026-11-30T08:11:43.020Z"),
    ("2026-11-30T17:11:51.603457+00:00", "2026-11-30T17:11:51.603456Z",
     "2026-11-30T17:11:51.603457Z", "2026-11-30T17:11:51.603458Z"),
])
def test_should_attach_to_the_earliest_pr_opened_at_or_after_a_fractional_utc_capture(
        tmp_path, captured_at, earlier, next_opened, later):
    append_branch_learning(tmp_path, 1, BRANCH_CAPTURED_AT,
                           captured_at=captured_at)
    github = FakeGitHub({ORDERS_BRANCH_PULLS_PATH: (200, [
        branch_pr(430, later), branch_pr(401, earlier),
        branch_pr(415, next_opened)])})

    result = attach(tmp_path, github)

    assert result["complete"] is True, result.get("failure")
    assert [each["pr"] for each in result["attached"]] == [
        "https://github.com/acme/orders/pull/415"]


@pytest.mark.parametrize("created_at", [
    None, "2026-12-03T11:30:00", "2026-12-03T11:30:00+01:00",
    "2026-12-03T11:30:00.badZ",
])
def test_should_keep_the_learning_unattached_when_a_pr_creation_time_is_invalid_as_utc(
        tmp_path, created_at):
    append_branch_learning(tmp_path, 1, BRANCH_CAPTURED_AT)
    github = FakeGitHub({ORDERS_BRANCH_PULLS_PATH: (200, [
        branch_pr(415, created_at)])})

    result = attach(tmp_path, github)

    assert result["complete"] is False
    assert result["attached"] == []
    assert len(result["unattached"]) == 1
    assert f"{created_at!r} is not a UTC time" in result["failure"]


def test_should_attach_a_branch_learning_to_a_pr_listed_on_the_second_page_of_the_branchs_prs(
        tmp_path):
    append_branch_learning(tmp_path, 1, BRANCH_CAPTURED_AT)
    full_first_page = [
        branch_pr(number, "2026-12-01T08:00:00Z")
        for number in range(1, github_reader.GITHUB_PAGE_SIZE + 1)]
    github = FakeGitHub({
        ORDERS_BRANCH_PULLS_PATH: (200, full_first_page),
        ORDERS_BRANCH_PULLS_PAGE_2_PATH: (200, [
            branch_pr(415, "2026-12-03T11:30:00Z")])})

    result = attach(tmp_path, github)

    assert github.paths_read == [ORDERS_BRANCH_PULLS_PATH,
                                 ORDERS_BRANCH_PULLS_PAGE_2_PATH]
    assert [each["pr"] for each in result["attached"]] == [
        "https://github.com/acme/orders/pull/415"]
    assert result["complete"] is True


def test_should_leave_a_branch_learning_unattached_when_the_branchs_only_pr_opened_before_its_capture(
        tmp_path):
    append_branch_learning(tmp_path, 1, BRANCH_CAPTURED_AT)
    github = FakeGitHub({ORDERS_BRANCH_PULLS_PATH: (200, [
        branch_pr(401, "2026-12-01T08:00:00Z")])})

    result = attach(tmp_path, github)

    assert result["attached"] == []
    assert [each["proof_key"] for each in result["unattached"]] == [
        ["gh:acme/orders:1", 1]]
    assert result["complete"] is True


@pytest.mark.parametrize("answer, cause", UNREADABLE_CAUSES)
def test_should_keep_the_learning_and_fail_completeness_naming_the_cause_when_github_cannot_list_the_branchs_prs(
        tmp_path, answer, cause):
    append_branch_learning(tmp_path, 1, BRANCH_CAPTURED_AT)
    if callable(answer):
        runner = answer
    else:
        runner = FakeGitHub({ORDERS_BRANCH_PULLS_PATH: answer})

    result = attach(tmp_path, runner)

    assert result["attached"] == []
    assert len(result["unattached"]) == 1
    assert result["complete"] is False
    assert FEATURE_BRANCH in result["failure"]
    assert cause in result["failure"]


def test_should_keep_the_learnings_of_a_still_open_pr_pending_and_stay_complete(
        tmp_path):
    append_pending(tmp_path, 1, NOW - timedelta(days=2))

    result = settle(tmp_path, FakeGitHub({ORDERS_PR_PATH: (200, {
        "state": "open", "merged_at": None})}))

    assert len(result["still_pending"]) == 1
    assert result["landed"] == []
    assert result["queued_again"] == []
    assert result["complete"] is True


STORE_READS = [
    pytest.param(settle, id="settle_pending_prs"),
    pytest.param(attach, id="attach_branch_prs"),
]


@pytest.mark.parametrize("read", STORE_READS)
def test_should_fail_completeness_naming_the_folder_when_the_learning_store_is_missing(
        tmp_path, read):
    missing_store = tmp_path / "no-such-store"

    result = read(missing_store, FakeGitHub({}))

    assert result["complete"] is False
    assert str(missing_store) in result["failure"]
    assert "missing" in result["failure"]


@pytest.mark.parametrize("read", STORE_READS)
def test_should_fail_completeness_naming_the_corrupt_line_when_the_store_holds_an_unreadable_record(
        tmp_path, read):
    append_pending(tmp_path, 1, NOW - timedelta(days=2))
    append_branch_learning(tmp_path, 2, BRANCH_CAPTURED_AT)
    day_file = sorted(tmp_path.glob("*.jsonl"))[-1]
    with day_file.open("a") as handle:
        handle.write('{"learning_outcome": "pending: broken\n')
    corrupt_line = len(day_file.read_text().splitlines())

    result = read(tmp_path, FakeGitHub({
        ORDERS_PR_PATH: (200, {"state": "open", "merged_at": None}),
        ORDERS_BRANCH_PULLS_PATH: (200, [])}))

    assert result["complete"] is False
    assert "unreadable learning sources" in result["failure"]
    assert f"{day_file.name}:{corrupt_line}" in result["failure"]


def test_should_keep_a_learning_pending_and_fail_completeness_naming_the_checkout_when_its_pr_names_no_repo_and_the_checkout_has_no_known_owner(
        tmp_path):
    unknown_checkout = "/work/unknown"
    append_pending(tmp_path, 1, NOW - timedelta(days=2), pr_url="412",
                   checkout=unknown_checkout)

    result = settle(tmp_path, FakeGitHub({}))

    assert len(result["still_pending"]) == 1
    assert result["complete"] is False
    assert unknown_checkout in result["failure"]

