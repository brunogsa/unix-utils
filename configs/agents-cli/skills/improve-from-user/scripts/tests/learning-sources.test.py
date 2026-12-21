"""Tests for learning_sources: which learning-store records
become learnings, and which side (AI or human) each one is on.

Every store is a fixture under pytest's tmp_path, filled
through learning_store.append_record, so the real queue is
never touched.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parent.parent
SHARED_SCRIPTS = SKILL_SCRIPTS.parents[2] / "scripts"
APPEND_SCRIPT = SHARED_SCRIPTS / "append-learning-record.py"
sys.path.insert(0, str(SHARED_SCRIPTS))
sys.path.insert(0, str(SKILL_SCRIPTS))
learning_store = importlib.import_module("learning_store")
learning_sources = importlib.import_module("learning_sources")

CAPTURED_AT = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
PR_URL = "https://github.com/acme/orders/pull/412"
OTHER_PR_URL = "https://github.com/acme/orders/pull/413"


def test_finding_author_and_mark_author_are_independent(tmp_path):
    store_record(tmp_path, finding_id="ai", outcome="APPLIED",
                 raised_by="correctness-review", severity="Important",
                 decided_by="ai_judge")
    store_record(tmp_path, finding_id="teammate", outcome="APPLIED",
                 raised_by="correctness-review", finding_author_kind="human",
                 decided_by="ai_judge")
    learnings, failures = learning_sources.list_learnings(tmp_path, pr=PR_URL)
    assert not failures
    assert {item["finding_id"]: item["source"] for item in learnings} == {
        "ai": "AI", "teammate": "human",
    }


def test_unverified_draft_feedback_keeps_the_words_without_teaching_a_proposed_answer(tmp_path):
    receipts = tmp_path / "draft-feedback"
    receipts.mkdir()
    data = {"pr": PR_URL, "finding_id": "draft:example", "state": "captured",
            "captured_at": "2026-12-02T09:30:00Z", "original_finding": "Retry loses state",
            "feedback_text": "AI? Which caller?", "resolution": "answered",
            "answer": "A proposed answer"}
    (receipts / "example.json").write_text(json.dumps(data))
    learnings, failures = learning_sources.list_learnings(tmp_path, pr=PR_URL)
    assert not failures
    assert [(r["note"], r["outcome"], r["answer"]) for r in learnings] == [
        ("AI? Which caller?", "captured", None)]


def store_record(folder, **fields):
    record = {
        "finding_id": "finding-retry-resend",
        "written_by": "address-verdicts",
        "pr": PR_URL,
        "captured_at": "2026-12-02T09:30:00Z",
        **fields,
    }
    learning_store.append_record(folder, record, now=CAPTURED_AT)


def test_should_list_an_ai_source_learning_for_the_pr_when_an_ai_reviewer_important_finding_ends_applied(
        tmp_path):
    store_record(
        tmp_path, outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer")
    store_record(
        tmp_path, finding_id="finding-other-pr", pr=OTHER_PR_URL,
        outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["severity"],
             each["outcome"]) for each in learnings] == [
        ("finding-retry-resend", "AI", "Important", "APPLIED")]


def test_should_list_the_learning_with_the_developers_decision_when_the_append_script_stored_a_record_carrying_that_decision(
        tmp_path):
    learning_folder = tmp_path / "learning"
    record = {
        "finding_id": "finding-retry-resend", "written_by": "address-verdicts",
        "pr": PR_URL, "captured_at": "2026-12-02T09:30:00Z",
        "outcome": "APPLIED", "raised_by": "quality-gate",
        "severity": "Important", "severity_source": "reviewer",
        "decided_by": "developer", "learning_outcome": "change landed"}

    appended = subprocess.run(
        [sys.executable, str(APPEND_SCRIPT), "--learning-folder",
         str(learning_folder)],
        input=json.dumps(record), cwd=tmp_path, capture_output=True, text=True)

    assert appended.returncode == 0, appended.stderr
    learnings, _ = learning_sources.list_learnings(learning_folder, pr=PR_URL)
    assert [(each["finding_id"], each["learning_outcome"])
            for each in learnings] == [("finding-retry-resend", "change landed")]


def test_should_list_an_ai_source_learning_when_an_ai_reviewer_recommended_finding_ends_applied(
        tmp_path):
    store_record(
        tmp_path, finding_id="finding-duplicated-logic",
        outcome="APPLIED", raised_by="pr-review",
        severity="Recommended", severity_source="reviewer",
        decided_by="developer")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["severity"])
            for each in learnings] == [
        ("finding-duplicated-logic", "AI", "Recommended")]


def test_should_list_one_human_source_learning_carrying_the_note_verbatim_when_a_developer_ai_marker_ends_skipped_with_that_note(
        tmp_path):
    note = "keep the retry, the vendor drops one call in ten"
    store_record(
        tmp_path, finding_id="marker-keep-retry", outcome="SKIPPED",
        raised_by="developer", decided_by="developer",
        severity="Recommended", severity_source="assumed",
        reason=note, developer_note=note)

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["outcome"],
             each["note"]) for each in learnings] == [
        ("marker-keep-retry", "human", "SKIPPED", note)]


def test_should_list_an_ai_source_learning_carrying_the_judges_evidence_when_an_address_skill_judge_rules_an_ai_finding_invalid(
        tmp_path):
    evidence = "src/orders/retry.py:48 - the resend is guarded by the dedup key"
    store_record(
        tmp_path, finding_id="finding-retry-resend", outcome="INVALID",
        raised_by="quality-gate", decided_by="ai_judge",
        severity="Important", severity_source="reviewer",
        reason="the resend never reaches the vendor twice",
        evidence=evidence)

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["outcome"],
             each["evidence"]) for each in learnings] == [
        ("finding-retry-resend", "AI", "INVALID", evidence)]


def test_should_list_a_human_source_learning_whatever_the_severity_when_a_teammates_pr_comment_is_addressed(
        tmp_path):
    store_record(
        tmp_path, finding_id="comment-rename-total", outcome="APPLIED",
        raised_by="maria-souza", written_by="address-pr-comments",
        decided_by="developer", severity="Nit",
        severity_source="assumed")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["severity"],
             each["raised_by"]) for each in learnings] == [
        ("comment-rename-total", "human", "Nit", "maria-souza")]


def test_should_list_a_human_source_learning_carrying_the_feedback_verbatim_when_address_ai_comments_applies_a_marker_in_a_spec(
        tmp_path):
    feedback = "drop the retry section"
    store_record(
        tmp_path, finding_id="marker-drop-retry-section",
        outcome="APPLIED", raised_by="developer",
        written_by="address-ai-comments", decided_by="developer",
        severity="Recommended", severity_source="assumed",
        developer_note=feedback)

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["outcome"],
             each["note"]) for each in learnings] == [
        ("marker-drop-retry-section", "human", "APPLIED", feedback)]


def test_should_record_the_severity_with_source_developer_when_the_developer_gives_it_and_source_assumed_for_an_unknown_token(
        tmp_path):
    store_record(
        tmp_path, finding_id="marker-last-page", outcome="APPLIED",
        raised_by="developer", written_by="address-ai-comments",
        decided_by="developer", severity="Important",
        severity_source="developer",
        developer_note="this drops the last page")
    store_record(
        tmp_path, finding_id="marker-typo-severity", outcome="APPLIED",
        raised_by="developer", written_by="address-ai-comments",
        decided_by="developer", severity="Recommended",
        severity_source="assumed",
        developer_note="rename the helper")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["severity"],
             each["severity_source"]) for each in learnings] == [
        ("marker-last-page", "Important", "developer"),
        ("marker-typo-severity", "Recommended", "assumed")]


def test_should_list_one_ai_source_learning_aimed_at_the_primary_reviewer_with_the_agreement_count_when_a_finding_was_found_by_1_of_3_runs(
        tmp_path):
    store_record(
        tmp_path,
        finding_id="quality-gate#23 [auto-review] `src/orders/retry.py:48` (found by 1 of 3 runs)",
        outcome="APPLIED", raised_by="auto-review",
        severity="Important", severity_source="reviewer",
        decided_by="ai_judge")
    store_record(
        tmp_path,
        finding_id="quality-gate#24 [auto-review] `src/orders/total.py:12` (found by 3 of 3 runs)",
        outcome="APPLIED", raised_by="auto-review",
        severity="Important", severity_source="reviewer",
        decided_by="ai_judge")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["source"], each["agreement"], each["aimed_at"])
            for each in learnings] == [
        ("AI", "found by 1 of 3 runs", ["primary reviewer"]),
        ("AI", "found by 3 of 3 runs", None)]


def test_should_list_a_learning_aimed_at_the_judge_when_the_developer_overrules_an_invalid_ruling(
        tmp_path):
    store_record(
        tmp_path, finding_id="finding-retry-resend", outcome="APPLIED",
        raised_by="quality-gate", written_by="address-verdicts",
        decided_by="developer", severity="Important",
        severity_source="reviewer",
        supersedes={"finding_id": "finding-retry-resend",
                    "captured_at": "2026-12-01T10:00:00Z"},
        overruled={"outcome": "INVALID",
                   "reason": "the resend never reaches the vendor twice"})

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["aimed_at"])
            for each in learnings] == [
        ("finding-retry-resend", ["judge"])]


def test_should_list_an_ai_source_learning_when_the_ai_judge_defers_an_important_ai_finding_and_a_human_source_one_when_the_developer_noted_the_deferral(
        tmp_path):
    store_record(
        tmp_path, finding_id="finding-retry-resend", outcome="SKIPPED",
        raised_by="quality-gate", decided_by="ai_judge",
        severity="Important", severity_source="reviewer",
        reason="deferred: the retry-dedup follow-up PR",
        evidence="src/orders/retry.py:48 - the resend repeats an accepted order")
    store_record(
        tmp_path, finding_id="finding-retry-resend-noted",
        outcome="SKIPPED", raised_by="quality-gate",
        decided_by="developer", severity="Important",
        severity_source="reviewer",
        reason="deferred: the retry-dedup follow-up PR",
        developer_note="fix it in the retry-dedup follow-up PR")
    store_record(
        tmp_path, finding_id="finding-plain-judge-skip",
        outcome="SKIPPED", raised_by="quality-gate",
        decided_by="ai_judge", severity="Important",
        severity_source="reviewer",
        reason="the guard already covers this path",
        evidence="src/orders/retry.py:60")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["outcome"])
            for each in learnings] == [
        ("finding-retry-resend", "AI", "SKIPPED"),
        ("finding-retry-resend-noted", "human", "SKIPPED")]


def test_should_list_no_learning_whatever_the_severity_when_an_ai_reviewer_finding_ends_skipped_because_the_user_skipped_it(
        tmp_path):
    for severity in ("Important", "Recommended", "Nit"):
        store_record(
            tmp_path, finding_id=f"finding-unmarked-{severity}",
            outcome="SKIPPED", raised_by="quality-gate",
            decided_by="developer", severity=severity,
            severity_source="reviewer", reason="user skipped it")

    assert learning_sources.list_learnings(tmp_path, pr=PR_URL)[0] == []


def test_should_list_no_learning_when_an_ai_reviewer_nit_finding_is_addressed_with_no_developer_note(
        tmp_path):
    store_record(
        tmp_path, finding_id="finding-rename-total", outcome="APPLIED",
        raised_by="pr-review", decided_by="developer", severity="Nit",
        severity_source="reviewer")
    store_record(
        tmp_path, finding_id="finding-rename-subtotal", outcome="APPLIED",
        raised_by="pr-review", decided_by="developer", severity="Nit",
        severity_source="reviewer", developer_note="   ")

    assert learning_sources.list_learnings(tmp_path, pr=PR_URL)[0] == []


def test_should_count_it_as_unnoted_and_list_no_learning_for_it_when_a_skipped_finding_note_is_empty_or_whitespace_only(
        tmp_path):
    empty_notes = {"empty": "", "spaces": "   ", "zero-width": "​",
                   "zero-width-among-spaces": " ​ ​ "}
    for name, note in empty_notes.items():
        store_record(
            tmp_path, finding_id=f"finding-skipped-{name}",
            outcome="SKIPPED", raised_by="pr-review",
            decided_by="developer", severity="Important",
            severity_source="reviewer", reason="user skipped it",
            developer_note=note)

    assert learning_sources.list_learnings(tmp_path, pr=PR_URL)[0] == []


def test_should_list_an_ai_source_learning_never_a_human_one_when_an_ai_review_bot_in_ci_posts_a_recommended_finding_under_a_bot_login_and_it_ends_applied(
        tmp_path):
    store_record(
        tmp_path, finding_id="comment-bot-unused-import",
        outcome="APPLIED", raised_by="review-bot[bot]",
        written_by="address-pr-comments", decided_by="developer",
        severity="Recommended", severity_source="reviewer")
    store_record(
        tmp_path, finding_id="comment-bot-run-under-a-person",
        outcome="APPLIED", raised_by="maria-souza",
        written_by="address-pr-comments", decided_by="developer",
        severity="Recommended", severity_source="reviewer")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["severity"])
            for each in learnings] == [
        ("comment-bot-unused-import", "AI", "Recommended"),
        ("comment-bot-run-under-a-person", "human", "Recommended")]


def test_should_list_a_human_source_learning_for_a_nit_carrying_a_developer_note_where_a_bare_ai_marker_counts_as_no_note(
        tmp_path):
    note = "the vendor API uses this name"
    store_record(
        tmp_path, finding_id="finding-rename-vendor-field",
        outcome="SKIPPED", raised_by="pr-review", decided_by="developer",
        severity="Nit", severity_source="reviewer",
        reason=note, developer_note=note)
    store_record(
        tmp_path, finding_id="finding-bare-pick-no-field",
        outcome="APPLIED", raised_by="pr-review", decided_by="developer",
        severity="Nit", severity_source="reviewer")
    store_record(
        tmp_path, finding_id="finding-bare-pick-empty-note",
        outcome="APPLIED", raised_by="pr-review", decided_by="developer",
        severity="Nit", severity_source="reviewer", developer_note="")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["note"])
            for each in learnings] == [
        ("finding-rename-vendor-field", "human", note)]


# address-pr-comments names the raiser of a PR comment that
# carries pr-review's footer "pr-review", although GitHub shows
# the developer's own login as its author.
def test_should_count_a_pr_comment_posted_under_the_developers_login_that_carries_pr_reviews_footer_as_source_ai(
        tmp_path):
    store_record(
        tmp_path, finding_id="comment-footer-under-developer-login",
        outcome="APPLIED", raised_by="pr-review",
        written_by="address-pr-comments", decided_by="developer",
        severity="Recommended", severity_source="reviewer")
    store_record(
        tmp_path, finding_id="comment-developer-own-no-footer",
        outcome="APPLIED", raised_by="developer",
        written_by="address-pr-comments", decided_by="developer",
        severity="Recommended", severity_source="assumed")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [(each["finding_id"], each["source"], each["raised_by"])
            for each in learnings] == [
        ("comment-footer-under-developer-login", "AI", "pr-review")]


UNPLANNED_TEST_PATH = "src/order/total.test.ts"
UNPLANNED_TEST_TITLE = "rounds a zero-quantity line to 0"


def store_unplanned_test(folder, written_by="test-sdd"):
    store_record(
        folder,
        kind="unplanned_test",
        finding_id=f"unplanned-test:{UNPLANNED_TEST_PATH}::{UNPLANNED_TEST_TITLE}",
        catch_position="unplanned-test",
        test_path=UNPLANNED_TEST_PATH, test_title=UNPLANNED_TEST_TITLE,
        target_phases=["to-spec", "to-plan"], written_by=written_by,
        pr=None)


def test_should_record_one_learning_aimed_at_to_spec_and_to_plan_with_no_developer_note_and_no_severity_for_an_unplanned_test_record_test_sdd_wrote_for_a_nit(
        tmp_path):
    store_unplanned_test(tmp_path)

    learnings, _ = learning_sources.list_learnings(tmp_path)

    assert [(each["source"], each["aimed_at"], each["note"],
             each["severity"]) for each in learnings] == [
        ("AI", ["to-spec", "to-plan"], None, None)]


def test_should_read_the_unplanned_tests_path_and_title_from_the_store_record_opening_no_verdict_file(
        tmp_path, monkeypatch):
    store_unplanned_test(tmp_path)
    real_open = open
    real_read_text = Path.read_text

    def refuse_verdict_open(file, *args, **kwargs):
        assert "review_" not in Path(file).name, file
        return real_open(file, *args, **kwargs)

    def refuse_verdict_read_text(self, *args, **kwargs):
        assert "review_" not in self.name, self
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr("builtins.open", refuse_verdict_open)
    monkeypatch.setattr(Path, "read_text", refuse_verdict_read_text)

    learnings, _ = learning_sources.list_learnings(tmp_path)

    assert not list(tmp_path.glob("review_*"))
    assert [(each["test_path"], each["test_title"])
            for each in learnings] == [
        (UNPLANNED_TEST_PATH, UNPLANNED_TEST_TITLE)]


def test_should_list_every_readable_learning_and_name_the_cut_off_line_when_a_day_file_holds_a_line_that_does_not_parse(
        tmp_path):
    store_record(
        tmp_path, finding_id="finding-readable-before-the-cut",
        outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer")
    day_file = next(tmp_path.glob("*.jsonl"))
    with open(day_file, "a", encoding="utf-8") as lines:
        lines.write('{"finding_id": "finding-cut-of\n')

    learnings, unreadable = learning_sources.list_learnings(
        tmp_path, pr=PR_URL)

    assert [each["finding_id"] for each in learnings] == [
        "finding-readable-before-the-cut"]
    assert [(each["path"], each["line"]) for each in unreadable] == [
        (str(day_file), 2)]


def test_should_aim_the_learning_at_the_primary_reviewer_when_the_run_count_is_written_with_a_leading_zero(
        tmp_path):
    store_record(
        tmp_path,
        finding_id="quality-gate#25 [auto-review] `src/orders/retry.py:48` (found by 01 of 3 runs)",
        outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [each["aimed_at"] for each in learnings] == [
        ["primary reviewer"]]


def test_should_list_an_applied_ai_finding_when_its_severity_is_written_in_lowercase_or_uppercase(
        tmp_path):
    for finding_id, severity in (("finding-lowercase", "important"),
                                 ("finding-uppercase", "RECOMMENDED")):
        store_record(
            tmp_path, finding_id=finding_id, outcome="APPLIED",
            raised_by="quality-gate", severity=severity,
            severity_source="reviewer", decided_by="developer")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert sorted(each["finding_id"] for each in learnings) == [
        "finding-lowercase", "finding-uppercase"]


CARRIED_FIELDS = ("landed_at", "pre_existing", "feedback_text",
                  "session_id", "repo", "branch")


def test_should_carry_the_landing_date_pre_existing_mark_feedback_text_session_repo_and_branch_of_a_record(
        tmp_path):
    store_record(
        tmp_path, outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer", landed_at="2026-12-02T11:45:00Z",
        pre_existing=True,
        feedback_text="the retry should not resend a taken order",
        session_id="471199da-a3ef-4cbe-9259-d76cc360e1e6",
        repo="owner-a/repo-a", branch="fix/retry-resend")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr=PR_URL)

    assert [{field: each[field] for field in CARRIED_FIELDS}
            for each in learnings] == [{
        "landed_at": "2026-12-02T11:45:00Z", "pre_existing": True,
        "feedback_text": "the retry should not resend a taken order",
        "session_id": "471199da-a3ef-4cbe-9259-d76cc360e1e6",
        "repo": "owner-a/repo-a", "branch": "fix/retry-resend"}]


def test_should_list_a_record_written_before_those_fields_existed_with_each_of_them_empty(
        tmp_path):
    store_record(
        tmp_path, outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer")

    learnings, unreadable = learning_sources.list_learnings(
        tmp_path, pr=PR_URL)

    assert unreadable == []
    assert [{field: each[field] for field in CARRIED_FIELDS}
            for each in learnings] == [
        {field: None for field in CARRIED_FIELDS}]


CLAIM_FIELDS = {
    "kind": "claim",
    "finding_ids": ["finding-retry-resend", "finding-late-ack"],
    "session_id": "6f1c0d2e-session",
    "claimed_at": "2026-12-02T09:30:00Z",
    "expires_at": "2026-12-03T09:30:00Z",
}


def test_should_not_report_a_claim_record_in_a_day_file_as_unreadable_nor_list_it_as_a_learning(
        tmp_path):
    store_record(
        tmp_path, outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer")
    learning_store.append_record(
        tmp_path, dict(CLAIM_FIELDS), now=CAPTURED_AT)

    learnings, unreadable = learning_sources.list_learnings(tmp_path)

    assert unreadable == []
    assert [each["finding_id"] for each in learnings] == [
        "finding-retry-resend"]


def test_should_return_a_day_files_claim_records_from_list_claims(
        tmp_path):
    store_record(
        tmp_path, outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer")
    learning_store.append_record(
        tmp_path, dict(CLAIM_FIELDS), now=CAPTURED_AT)

    claims = learning_sources.list_claims(tmp_path)

    assert claims == [CLAIM_FIELDS]


def test_should_not_list_the_learnings_of_another_repo_s_pr_that_has_the_same_number(
        tmp_path):
    store_record(
        tmp_path, outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer")

    learnings, _ = learning_sources.list_learnings(
        tmp_path, pr="https://github.com/acme/billing/pull/412")

    assert learnings == []


def test_should_list_the_learnings_of_a_pr_named_by_its_bare_number_when_the_store_holds_its_url(
        tmp_path):
    store_record(
        tmp_path, outcome="APPLIED", raised_by="quality-gate",
        severity="Important", severity_source="reviewer",
        decided_by="developer")

    learnings, _ = learning_sources.list_learnings(tmp_path, pr="412")

    assert [each["finding_id"] for each in learnings] == [
        "finding-retry-resend"]

