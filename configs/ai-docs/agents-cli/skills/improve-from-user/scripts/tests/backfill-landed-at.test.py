"""Tests for backfill-landed-at.py: it dates each "change
landed" learning that has no landing date, from the merge
time of its PR.

Every store is a fixture under pytest's tmp_path. GitHub is a
fake runner returning (HTTP status, body) per API path, so no
test calls gh.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parent.parent
SCRIPT = SKILL_SCRIPTS / "backfill-landed-at.py"
CHECKOUT_SKILL_SCRIPTS = SKILL_SCRIPTS.parent if SKILL_SCRIPTS.name == "mutants" else SKILL_SCRIPTS
CLAUDE_DIR = CHECKOUT_SKILL_SCRIPTS.parents[2]
SHARED_SCRIPTS = CLAUDE_DIR / "scripts"
AUDIT_SCRIPTS = CLAUDE_DIR / "lib" / "review" / "scripts"
sys.path.insert(0, str(AUDIT_SCRIPTS))
sys.path.insert(0, str(SHARED_SCRIPTS))
sys.path.insert(0, str(SKILL_SCRIPTS))
learning_recovery = importlib.import_module("learning_recovery")
github_reader = learning_recovery.github_reader
learning_store = importlib.import_module("learning_store")
learning_sources = importlib.import_module("learning_sources")
learning_dedupe = importlib.import_module("learning_dedupe")

NOW = datetime(2026, 12, 5, 9, 30, tzinfo=timezone.utc)
ORDERS_PR_URL = "https://github.com/acme/orders/pull/412"
ORDERS_PR_PATH = "repos/acme/orders/pulls/412"
BILLING_PR_URL = "https://github.com/acme/billing/pull/77"
BILLING_PR_PATH = "repos/acme/billing/pulls/77"
ORDERS_CHECKOUT = "/work/orders"
BILLING_CHECKOUT = "/work/billing"
CHECKOUT_REMOTES = {ORDERS_CHECKOUT: "acme/orders",
                    BILLING_CHECKOUT: "acme/billing"}
MERGED_BODY = {"state": "closed", "merged_at": "2026-12-03T22:30:00Z"}


def load_script():
    spec = importlib.util.spec_from_file_location(
        "backfill_landed_at", SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


backfill_landed_at = load_script()


def remote_of(checkout):
    return CHECKOUT_REMOTES.get(checkout)


def no_sleep(_seconds):
    return None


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


def landed_learning(finding_id, *, pr: str | None = ORDERS_PR_URL,
                    checkout=ORDERS_CHECKOUT, **extra):
    """A finding the developer decided as "change landed" with
    no landing date, as the address skills wrote it."""
    record = {
        "finding_id": finding_id, "written_by": "address-verdicts",
        "catch_position": "review", "captured_at": "2026-12-01T09:00:00Z",
        "outcome": "APPLIED", "raised_by": "quality-gate",
        "severity": "Important", "severity_source": "reviewer",
        "decided_by": "developer", "learning_outcome": "change landed",
        "repo": checkout}
    if pr:
        record["pr"] = pr
    record.update(extra)
    return record


def store(folder, record):
    captured = datetime.fromisoformat(record["captured_at"])
    learning_store.append_record(folder, record, now=captured)


def backfill(folder, runner):
    return backfill_landed_at.backfill_landed_at(
        folder, runner=runner, resolve_repo=remote_of, sleep=no_sleep,
        now=NOW)


def current_learnings(folder):
    """The latest learning of each finding, as the readers see
    the store."""
    learnings, _ = learning_sources.list_learnings(folder)
    return learning_dedupe.merge_learnings(learnings)["queued"]


def landing_dates(folder):
    return {each["finding_id"]: each.get("landed_at")
            for each in current_learnings(folder)}


def stored_records(folder):
    return [json.loads(line) for day_file in sorted(folder.glob("*.jsonl"))
            for line in day_file.read_text().splitlines()]


def test_should_write_a_landing_record_dated_at_its_prs_merge_time_for_each_change_landed_learning_with_no_landing_date(
        tmp_path):
    store(tmp_path, landed_learning("finding-retry-resend"))
    store(tmp_path, landed_learning(
        "finding-total-rounding", captured_at="2026-11-20T09:00:00Z"))
    store(tmp_path, landed_learning(
        "finding-already-dated", landed_at="2026-12-02T08:00:00Z"))
    github = FakeGitHub({ORDERS_PR_PATH: (200, MERGED_BODY)})

    result = backfill(tmp_path, github)

    assert landing_dates(tmp_path) == {
        "finding-retry-resend": "2026-12-03T22:30:00Z",
        "finding-total-rounding": "2026-12-03T22:30:00Z",
        "finding-already-dated": "2026-12-02T08:00:00Z"}
    written = [each for each in stored_records(tmp_path)
               if each.get("landed_at") == "2026-12-03T22:30:00Z"]
    assert sorted(each["finding_id"] for each in written) == [
        "finding-retry-resend", "finding-total-rounding"]
    assert {each["learning_outcome"] for each in written} == {
        "change landed"}
    assert {each["pr"] for each in written} == {ORDERS_PR_URL}
    assert github.paths_read == [ORDERS_PR_PATH]
    assert result["complete"] is True
    assert result["undated"] == []


def test_should_not_read_github_again_for_a_learning_an_earlier_run_already_dated(
        tmp_path):
    store(tmp_path, landed_learning("finding-retry-resend"))
    backfill(tmp_path, FakeGitHub({ORDERS_PR_PATH: (200, MERGED_BODY)}))
    second_run = FakeGitHub({})

    result = backfill(tmp_path, second_run)

    assert second_run.paths_read == []
    assert result["undated"] == []
    assert len(stored_records(tmp_path)) == 2


def test_should_leave_a_change_landed_learning_with_no_pr_undated_and_list_it_by_name(
        tmp_path):
    store(tmp_path, landed_learning("finding-no-pr", pr=None))
    store(tmp_path, landed_learning("finding-retry-resend"))
    records_before = stored_records(tmp_path)
    github = FakeGitHub({ORDERS_PR_PATH: (200, MERGED_BODY)})

    result = backfill(tmp_path, github)

    assert [each["name"] for each in result["undated"]] == [
        "finding-no-pr"]
    assert "no PR" in result["undated"][0]["cause"]
    assert landing_dates(tmp_path)["finding-no-pr"] is None
    assert len(stored_records(tmp_path)) == len(records_before) + 1


def test_should_stop_listing_a_no_pr_learning_as_undated_once_a_later_record_of_its_finding_identity_carries_a_landing_date(
        tmp_path):
    store(tmp_path, landed_learning("finding-no-pr", pr=None))
    assert [each["name"] for each in
            backfill(tmp_path, FakeGitHub({}))["undated"]] == [
        "finding-no-pr"]
    store(tmp_path, landed_learning(
        "finding-no-pr", pr=None, captured_at="2026-12-04T09:00:00Z",
        landed_at="2026-12-03T18:00:00Z"))

    result = backfill(tmp_path, FakeGitHub({}))

    assert result["undated"] == []
    assert result["complete"] is True
    assert landing_dates(tmp_path) == {
        "finding-no-pr": "2026-12-03T18:00:00Z"}


def test_should_stop_listing_a_no_pr_learning_keyed_by_proof_key_once_a_later_record_of_that_key_carries_a_landing_date(
        tmp_path):
    keyed = {"proof_key": ["gh:acme/orders:9", 1], "comment": "note 9"}
    first = landed_learning("ignored", pr=None, **keyed)
    del first["finding_id"]
    store(tmp_path, first)
    assert [each["name"] for each in
            backfill(tmp_path, FakeGitHub({}))["undated"]] == [
        "gh:acme/orders:9"]
    later = dict(first, captured_at="2026-12-04T09:00:00Z",
                 landed_at="2026-12-03T18:00:00Z")
    store(tmp_path, later)

    result = backfill(tmp_path, FakeGitHub({}))

    assert result["undated"] == []


def test_should_leave_the_learnings_undated_and_list_each_with_the_cause_when_their_pr_cannot_be_read_or_has_no_merge_time(
        tmp_path, capsys):
    store(tmp_path, landed_learning("finding-unreadable"))
    store(tmp_path, landed_learning(
        "finding-unmerged", pr=BILLING_PR_URL, checkout=BILLING_CHECKOUT))
    store(tmp_path, landed_learning(
        "finding-merged", pr="https://github.com/acme/orders/pull/500"))
    github = FakeGitHub({
        ORDERS_PR_PATH: (503, {}),
        BILLING_PR_PATH: (200, {"state": "closed", "merged_at": None}),
        "repos/acme/orders/pulls/500": (200, MERGED_BODY)})

    result = backfill(tmp_path, github)

    causes = {each["name"]: each["cause"] for each in result["undated"]}
    assert sorted(causes) == ["finding-unmerged", "finding-unreadable"]
    assert "503" in causes["finding-unreadable"]
    assert ORDERS_PR_URL in causes["finding-unreadable"]
    assert "no merge time" in causes["finding-unmerged"]
    assert landing_dates(tmp_path) == {
        "finding-unreadable": None, "finding-unmerged": None,
        "finding-merged": "2026-12-03T22:30:00Z"}
    assert result["complete"] is False

    exit_code = backfill_landed_at.main(
        ["--learning-folder", str(tmp_path)], runner=github,
        resolve_repo=remote_of, sleep=no_sleep)

    assert exit_code == 1
    assert "finding-unreadable" in capsys.readouterr().err


def test_should_date_a_developer_noted_learning_that_has_no_raised_by_and_keep_it_listed(
        tmp_path):
    store(tmp_path, landed_learning(
        "finding-noted", raised_by=None,
        developer_note="the retry must not resend a taken order"))
    github = FakeGitHub({ORDERS_PR_PATH: (200, MERGED_BODY)})

    result = backfill(tmp_path, github)

    assert result["undated"] == []
    assert landing_dates(tmp_path) == {
        "finding-noted": "2026-12-03T22:30:00Z"}


def test_should_list_a_learning_undated_with_the_append_error_and_fail_completeness_when_its_dated_record_is_refused(
        tmp_path, monkeypatch):
    refusing = tmp_path / "refuse.py"
    refusing.write_text("import sys; sys.exit('disk full')")
    monkeypatch.setattr(backfill_landed_at, "APPEND_SCRIPT", refusing)
    store(tmp_path, landed_learning("finding-refused"))

    result = backfill(tmp_path, FakeGitHub({ORDERS_PR_PATH: (200, MERGED_BODY)}))

    assert result["undated"] == [
        {"name": "finding-refused", "cause": "disk full"}]
    assert result["complete"] is False

