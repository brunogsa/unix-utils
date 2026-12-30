from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "review-state.py"
sys.path.insert(0, str(SCRIPT.parents[1] / "lib"))
from review.tests.test_decisions import (
    ACCEPTED, BLOCKED, ENVIRONMENT, FAILED, MERGE, PACKAGES, PASSED, RECOVERY, REPAIR, TEST_FILE,
    review, stalled_reviews,
)
from review.tests.test_history import (
    CHECK, FIRST_HEAD, RENAMED, REVIEWER, SECOND_HEAD, assignment, candidate, challenge, recovery,
)


def record_for(*rounds: dict) -> dict:
    expected = assignment(rounds[-1]["revision"])
    for current in rounds:
        current.update(scope=expected["scope"], criteria=expected["criteria"])
        for item in current["candidates"]:
            item.update(ruling_id=item["id"], ruling_revision=current["revision"], ruling_round=current["index"])
    return {"assignment": expected, "rounds": list(rounds)}


class ReviewInputs(NamedTuple):
    expected_assignment: dict | None = None
    actual_revision: str | None = None


def run_cli(directory: Path, record: dict, *, inputs: ReviewInputs = ReviewInputs(),
            raw: str | None = None, stdin: bool = False) -> subprocess.CompletedProcess:
    expected, revision = inputs
    saved = directory / "record.json"
    intended = directory / "expected.json"
    content = json.dumps(record) if raw is None else raw
    saved.write_text(content)
    intended.write_text(json.dumps(record["assignment"] if expected is None else expected))
    before = {path: path.read_bytes() for path in directory.iterdir()}
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "-" if stdin else saved.name, "--expected-assignment", intended.name,
         "--actual-revision", record["assignment"]["revision"] if revision is None else revision],
        cwd=directory, input=content if stdin else "", text=True, capture_output=True,
    )
    assert {path: path.read_bytes() for path in directory.iterdir()} == before
    return result


def decision(directory: Path, record: dict, *, stdin: bool = False) -> dict:
    result = run_cli(directory, record, stdin=stdin)
    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert "result" in response, response
    return response


def assert_invalid(result: subprocess.CompletedProcess, field: str):
    assert result.returncode == 1, result.stdout
    assert field in result.stderr.lower()
    assert "Traceback" not in result.stderr
    assert not result.stdout


def follow_up() -> dict:
    initial = review(1, discovered=(PACKAGES,), remaining=(PACKAGES,))
    initial["comparison"] = "full"
    final = review(2, attempted=(PACKAGES,), closed=(PACKAGES,))
    final["comparison"] = "delta"
    return record_for(initial, final)


def with_finding(category: str) -> dict:
    record = follow_up()
    current = record["rounds"][-1]
    current["candidates"] = [dict(
        candidate(ENVIRONMENT), category=category, ruling_id=ENVIRONMENT,
        ruling_round=2, ruling_revision=current["revision"],
        evidence="The environment resolves to a sibling checkout",
        reason="Changing the sibling checkout alters the installed tools",
    )]
    return record


def test_returns_only_the_confirmed_repair_when_a_suggestion_and_a_duplicate_accompany_a_regression(tmp_path):
    record = with_finding("regression")
    current = record["rounds"][-1]
    regression = current["candidates"][0]
    current["candidates"].extend([
        dict(regression, id="rename", ruling_id="rename", category="suggestion", reason="Optional rename"),
        dict(regression, id="other-link", ruling_id="other-link", ruling="duplicate", reason=ENVIRONMENT),
    ])
    current.update(remaining=[ENVIRONMENT], verdict="fail")
    current["specialists"][0]["outcome"] = "fail"
    result = decision(tmp_path, record)
    assert result["actions"] == {ENVIRONMENT: "repair"}
    assert result["open_ids"] == [ENVIRONMENT]


def test_blocks_approval_when_a_follow_up_confirms_a_newly_reported_unmet_explicit_requirement(tmp_path):
    record = with_finding("requirement")
    record["rounds"][-1]["remaining"] = [ENVIRONMENT]
    result = decision(tmp_path, record)
    assert result["result"] == "blocked"
    assert result["open_ids"] == [ENVIRONMENT]
    assert not result["can_review"]


def test_blocks_approval_when_a_follow_up_confirms_a_new_serious_safety_risk(tmp_path):
    record = with_finding("safety")
    current = record["rounds"][-1]
    current["remaining"] = [ENVIRONMENT]
    result = decision(tmp_path, record)
    assert result["result"] == "blocked"
    assert result["open_ids"] == [ENVIRONMENT]
    current["verdict"] = "fail"
    current["specialists"][0]["outcome"] = "fail"
    assert decision(tmp_path, record)["actions"] == {ENVIRONMENT: "repair"}


def test_keeps_a_verified_unrelated_defect_advisory_on_follow_up(tmp_path):
    result = decision(tmp_path, with_finding("unrelated"))
    assert result["result"] == "pass"
    assert result["actions"] == {}
    assert result["open_ids"] == []


@pytest.mark.parametrize("stdin", [False, True])
def test_accepts_a_clean_review_with_no_candidates_after_all_required_checks_pass(tmp_path, stdin):
    result = decision(tmp_path, record_for(review(1)), stdin=stdin)
    assert result["result"] == "pass"
    assert result["pending_work"] == []
    assert result["actions"] == {}
    assert not result["can_review"]


@pytest.mark.parametrize("field", ["ruling_id", "ruling_revision", "ruling_round", "reason"])
def test_holds_a_review_when_a_ruling_lacks_its_binding_or_reason(tmp_path, field):
    record = with_finding("unrelated")
    del record["rounds"][-1]["candidates"][0][field]
    assert_invalid(run_cli(tmp_path, record), field)


@pytest.mark.parametrize(("field", "value"), [
    ("ruling_revision", f"{1:040x}"), ("ruling_round", 1), ("ruling_id", "foreign"),
])
def test_holds_a_review_when_a_ruling_is_stale_or_outside_the_submitted_batch(tmp_path, field, value):
    record = with_finding("unrelated")
    record["rounds"][-1]["candidates"][0][field] = value
    assert_invalid(run_cli(tmp_path, record), field)


def test_holds_a_review_when_two_rulings_conflict_for_the_same_candidate(tmp_path):
    record = with_finding("unrelated")
    batch = record["rounds"][-1]["candidates"]
    batch.append(dict(batch[0], ruling="rejected", reason="Cannot reproduce"))
    assert_invalid(run_cli(tmp_path, record), ENVIRONMENT)


def test_binds_a_ruling_to_the_submitted_alias_before_reusing_the_original_identity(tmp_path):
    record = record_for(*stalled_reviews()[:2])
    initial, current = record["rounds"]
    initial["candidates"][0]["aliases"] = [RENAMED]
    submitted = dict(candidate(RENAMED), ruling_id=RENAMED, ruling_round=2, ruling_revision=current["revision"])
    current["candidates"] = [submitted]
    assert decision(tmp_path, record)["stalls"] == {PACKAGES: 1}
    submitted["ruling_id"] = PACKAGES
    assert_invalid(run_cli(tmp_path, record), "ruling_id")


@pytest.mark.parametrize("source", ["checks", "specialists"])
@pytest.mark.parametrize("outcome", [None, "pending", "fail", "blocked", "baseline"])
def test_blocks_acceptance_without_current_checks_and_every_required_specialist_approval(tmp_path, source, outcome):
    record = follow_up()
    entries = record["rounds"][-1][source]
    if outcome is None:
        entries.clear()
    else:
        entries[0]["outcome"] = outcome
    result = decision(tmp_path, record)
    missing = CHECK if source == "checks" else REVIEWER
    assert missing in result["pending_work"]
    assert result["result"] in ("pending", "blocked")
    assert not result["can_review"]
    assert result["actions"] == {}


def test_refuses_specialist_approval_from_an_earlier_revision_even_when_current_checks_pass(tmp_path):
    record = follow_up()
    previous, current = record["rounds"]
    current["specialists"][0]["revision"] = previous["revision"]
    assert_invalid(run_cli(tmp_path, record), "revision")


def test_refuses_passing_checks_from_an_earlier_revision_despite_current_approvals(tmp_path):
    record = follow_up()
    previous, current = record["rounds"]
    current["checks"][0]["revision"] = previous["revision"]
    assert_invalid(run_cli(tmp_path, record), "revision")


@pytest.mark.parametrize("field", ["scope", "criteria", "review_id", "base", "mode", "reviewers", "checks"])
def test_rejects_a_record_for_a_different_intended_assignment(tmp_path, field):
    record = follow_up()
    expected = dict(record["assignment"])
    expected[field] = {
        "scope": "service", "criteria": ["Preserve old packages"], "review_id": "another-review",
        "base": "f" * 40, "mode": "single", "reviewers": ["security-reviewer"], "checks": ["lint"],
    }[field]
    assert_invalid(run_cli(tmp_path, record, inputs=ReviewInputs(expected_assignment=expected)), field)


def test_rejects_a_record_from_a_different_artifact_revision(tmp_path):
    assert_invalid(run_cli(tmp_path, follow_up(), inputs=ReviewInputs(actual_revision="d" * 40)), "revision")


@pytest.mark.parametrize(("field", "value"), [("scope", "install.sh and setup.py"), ("criteria", ["Verify rollback"])])
def test_requires_a_full_assessment_for_a_changed_assignment_while_preserving_rounds_already_spent(
    tmp_path, field, value,
):
    record = follow_up()
    record["assignment"][field] = value
    current = record["rounds"][-1]
    assert_invalid(run_cli(tmp_path, record), field)
    current[field] = value
    assert_invalid(run_cli(tmp_path, record), "full")
    current["comparison"] = "full"
    result = decision(tmp_path, record)
    assert result["round"] == 2
    assert result["result"] == "pass"
    assert result["closed_ids"] == [PACKAGES]


SECOND_REVIEWER = "testing-reviewer"
RENAME = "rename-package-list"


def pending_follow_up() -> dict:
    previous = review(1, discovered=(PACKAGES,), remaining=(PACKAGES,))
    previous["candidates"].append(dict(
        candidate(RENAME), category="suggestion", evidence="Two package lists have similar names",
        reason="Naming the batch list explicitly would clarify the installation order",
    ))
    previous["specialists"].append(dict(previous["specialists"][0], name=SECOND_REVIEWER, outcome="pass"))
    current = review(2, attempted=(PACKAGES,))
    current.update(comparison="delta", verdict="pending", specialists=[], checks=[], focus={
        "changed_paths": ["install.sh"], "affected_reviewers": [REVIEWER],
        "applied_advisories": [RENAME], "disputes": {},
    })
    record = record_for(previous, current)
    record["assignment"]["reviewers"].append(SECOND_REVIEWER)
    return record


def pending_dispatch(tmp_path, record):
    response = decision(tmp_path, record)
    assert "dispatch" in response, response
    return response["dispatch"]


def test_first_dispatch_assigns_every_reviewer_a_full_review_of_the_pinned_assignment(tmp_path):
    current = review(1)
    current.update(verdict="pending", specialists=[], checks=[])
    record = record_for(current)
    record["assignment"]["reviewers"].append(SECOND_REVIEWER)
    dispatch = pending_dispatch(tmp_path, record)
    assert dispatch["assignment"] == record["assignment"]
    assert dispatch["reviewers"] == {REVIEWER: "full", SECOND_REVIEWER: "full"}


def test_delta_dispatch_focuses_affected_reviewers_and_requests_confirmation_from_the_rest(tmp_path):
    record = pending_follow_up()
    dispatch = pending_dispatch(tmp_path, record)
    assert dispatch["reviewers"] == {REVIEWER: "delta", SECOND_REVIEWER: "confirm"}
    assert dispatch["prior_revision"] == record["rounds"][0]["revision"]
    assert dispatch["changed_paths"] == ["install.sh"]
    assert dispatch["open_ids"] == [PACKAGES]
    assert sorted(dispatch["selected_ids"]) == sorted([PACKAGES, RENAME])


UNCHANGED_TESTS = "Only install.sh changed. The test files and test runner are identical."


def test_delta_skips_a_previously_passing_specialist_with_documented_unchanged_inputs(tmp_path):
    record = pending_follow_up()
    current = record["rounds"][-1]
    current["focus"]["unchanged_inputs"] = {SECOND_REVIEWER: UNCHANGED_TESTS}
    dispatch = pending_dispatch(tmp_path, record)
    assert dispatch["reviewers"] == {REVIEWER: "delta", SECOND_REVIEWER: "skip"}


def test_delta_passes_without_another_submission_from_the_skipped_specialist(tmp_path):
    record = pending_follow_up()
    current = record["rounds"][-1]
    current["focus"].update(unchanged_inputs={SECOND_REVIEWER: UNCHANGED_TESTS}, applied_advisories=[])
    completed = review(2, attempted=(PACKAGES,), closed=(PACKAGES,))
    current.update(verdict=PASSED, closed=[PACKAGES], checks=completed["checks"], specialists=completed["specialists"])
    result = decision(tmp_path, record)
    assert result["result"] == PASSED
    assert result["pending_work"] == []


@pytest.mark.parametrize(("reviewer", "outcome", "affected", "reason"), [
    pytest.param(SECOND_REVIEWER, PASSED, [REVIEWER], "  ", id="blank-reason"),
    pytest.param(SECOND_REVIEWER, PASSED, [REVIEWER, SECOND_REVIEWER], UNCHANGED_TESTS, id="affected"),
    pytest.param(SECOND_REVIEWER, FAILED, [REVIEWER], UNCHANGED_TESTS, id="previous-failure"),
    pytest.param(REVIEWER, PASSED, [SECOND_REVIEWER], "The harness rules are identical", id="mandatory-harness"),
])
def test_delta_rejects_an_ineligible_request_to_skip_a_specialist(tmp_path, reviewer, outcome, affected, reason):
    record = pending_follow_up()
    previous, current = record["rounds"]
    specialists = {item["name"]: item for item in previous["specialists"]}
    specialists[reviewer]["outcome"] = outcome
    current["focus"].update(affected_reviewers=affected, unchanged_inputs={reviewer: reason})
    assert_invalid(run_cli(tmp_path, record), "unchanged_inputs")


@pytest.mark.parametrize(("field", "value"), [("scope", "install.sh and setup.py"), ("criteria", ["Verify rollback"])])
def test_dispatch_rechecks_everything_and_retains_open_findings_when_the_assignment_changes(tmp_path, field, value):
    record = pending_follow_up()
    record["assignment"][field] = value
    current = record["rounds"][-1]
    current[field] = value
    current["comparison"] = "full"
    current["focus"]["affected_reviewers"] = []
    dispatch = pending_dispatch(tmp_path, record)
    assert dispatch["reviewers"] == {REVIEWER: "full", SECOND_REVIEWER: "full"}
    assert dispatch["open_ids"] == [PACKAGES]


def test_delta_dispatch_sends_only_new_regressions_changed_evidence_and_material_disputes_for_judgment(tmp_path):
    record = pending_follow_up()
    previous, current = record["rounds"]
    output: dict = dict(candidate("install-output"), evidence="Batch mode suppresses progress messages")
    order: dict = dict(candidate("package-order"), evidence="The package list puts pytest before pip")
    link: dict = dict(candidate("install-link"), aliases=["symlink-target"], evidence="The installer uses a relative link")
    for claim in (output, order, link):
        claim.update(category="regression", severity="Important", ruling="rejected", reason="Matches the baseline",
                     ruling_id=claim["id"], ruling_revision=previous["revision"], ruling_round=1)
        previous["candidates"].append(claim)
    current["focus"]["disputes"] = {"package-order": "The new installer requires pip before pytest"}
    current["candidates"] = [
        dict(candidate(MERGE), category="regression", severity="Important", ruling_id=MERGE, ruling_round=2,
             ruling_revision=current["revision"]),
        dict(candidate(ENVIRONMENT), category="regression", severity="Important"),
        dict(link, id="symlink-target", aliases=[]), deepcopy(previous["candidates"][1]),
        dict(output, evidence="Batch output now omits failed packages"), dict(order),
        dict(candidate("format-output"), category="suggestion", severity="Minor"),
    ]
    for item in current["candidates"][1:]:
        for field in ("ruling", "reason", "ruling_id", "ruling_round", "ruling_revision"):
            item.pop(field, None)
    dispatch = pending_dispatch(tmp_path, record)
    assert sorted(dispatch["judge_ids"]) == sorted([ENVIRONMENT, "install-output", "package-order"])


def test_judgment_repair_reads_a_legacy_recommendation_but_refuses_it_as_a_new_confirmed_regression():
    from review.history import InvalidHistory, require_continuity, validate_record

    record = with_finding("regression")
    initial, current = record["rounds"]
    current["candidates"][0]["severity"] = "Recommended"
    previous = record_for(deepcopy(initial))
    expected = record["assignment"]
    saved = validate_record(previous, expected_assignment=previous["assignment"], actual_revision=initial["revision"])
    proposed = validate_record(record, expected_assignment=expected, actual_revision=current["revision"])
    with pytest.raises(InvalidHistory, match="severity"):
        require_continuity(previous=previous, history=record, saved=saved, proposed=proposed)


def pending_regression(key: str, evidence: str) -> dict:
    return dict(id=key, category="regression", severity="Important", aliases=[], evidence=evidence)


def previously_rejected(previous: dict, claim: dict) -> dict:
    return dict(claim, ruling="rejected", reason="Matches the baseline", ruling_id=claim["id"],
                ruling_revision=previous["revision"], ruling_round=1)


def test_judgment_repair_filters_unchanged_aliases_and_recommendations_even_without_focus(tmp_path):
    record = pending_follow_up()
    previous, current = record["rounds"]
    del current["focus"]
    link = pending_regression("install-link", "The installer uses a relative link")
    output = pending_regression("install-output", "Batch mode suppresses progress messages")
    previous["candidates"].extend([
        previously_rejected(previous, dict(link, aliases=["symlink-target"])),
        previously_rejected(previous, output),
    ])
    current["candidates"] = [
        dict(link, id="symlink-target"),
        dict(pending_regression("prompt", "Batch mode asks for confirmation"), severity="Recommended"),
        dict(output, evidence="Batch output now omits failed packages"),
        pending_regression(ENVIRONMENT, "The virtual environment resolves to a sibling checkout"),
        dict(pending_regression("rollback", "The installer omits the required rollback"), category="requirement"),
    ]
    dispatch = pending_dispatch(tmp_path, record)
    assert dispatch["changed_paths"] is None
    assert sorted(dispatch["judge_ids"]) == sorted(["install-output", ENVIRONMENT, "rollback"])


@pytest.mark.parametrize("evidence", ["The installer uses a relative link ", "The installer  uses a relative link"])
def test_judgment_repair_skips_whitespace_only_changes_but_keeps_new_and_changed_regressions(tmp_path, evidence):
    record = pending_follow_up()
    previous, current = record["rounds"]
    link = pending_regression("install-link", "The installer uses a relative link")
    output = pending_regression("install-output", "Batch mode suppresses progress messages")
    previous["candidates"].extend([previously_rejected(previous, link), previously_rejected(previous, output)])
    current["candidates"] = [
        dict(link, evidence=evidence),
        dict(output, evidence="Batch output now omits failed packages"),
        pending_regression(ENVIRONMENT, "The virtual environment resolves to a sibling checkout"),
    ]
    dispatch = pending_dispatch(tmp_path, record)
    assert sorted(dispatch["judge_ids"]) == sorted(["install-output", ENVIRONMENT])


@pytest.mark.parametrize(("field", "value"), [
    pytest.param("affected_reviewers", ["unknown-reviewer"], id="unknown-reviewer"),
    pytest.param("applied_advisories", ["unknown-suggestion"], id="unknown-advisory"),
    pytest.param("changed_paths", None, id="missing-changed-paths"),
])
def test_dispatch_refuses_unknown_reviewers_unknown_advisories_or_missing_changed_paths(tmp_path, field, value):
    record = pending_follow_up()
    focus = record["rounds"][-1]["focus"]
    if value is None:
        del focus[field]
    else:
        focus[field] = value
    assert_invalid(run_cli(tmp_path, record), field)


def test_dispatch_requires_fresh_evidence_for_an_applied_suggestion_before_approval(tmp_path):
    record = pending_follow_up()
    current = record["rounds"][-1]
    completed = review(2, attempted=(PACKAGES,), closed=(PACKAGES,))
    current.update(verdict="pass", closed=[PACKAGES], checks=completed["checks"], specialists=completed["specialists"])
    current["specialists"].append(dict(current["specialists"][0], name=SECOND_REVIEWER))
    assert_invalid(run_cli(tmp_path, record), "advisory_evidence")


def test_dispatch_refuses_a_confirmed_minor_regression_as_a_follow_up_blocker(tmp_path):
    record = with_finding("regression")
    current = record["rounds"][-1]
    current["focus"] = {
        "changed_paths": ["install.sh"], "affected_reviewers": [REVIEWER],
        "applied_advisories": [], "disputes": {},
    }
    current["candidates"][0]["severity"] = "Minor"
    assert_invalid(run_cli(tmp_path, record), "severity")


def mixed_review() -> dict:
    initial = review(1, discovered=(MERGE, PACKAGES), remaining=(MERGE, PACKAGES))
    current = review(2, discovered=(ENVIRONMENT, TEST_FILE), attempted=(MERGE, PACKAGES),
                     closed=(MERGE,), remaining=(PACKAGES, ENVIRONMENT, TEST_FILE))
    current["comparison"] = "delta"
    return record_for(initial, current)


def test_closes_interrupted_integration_and_charges_one_dependency_stall_while_opening_two_confirmed_defects_at_zero(
    tmp_path,
):
    result = decision(tmp_path, mixed_review())
    assert result["closed_ids"] == [MERGE]
    assert result["round"] == 2
    assert result["result"] == "fail"
    assert set(result["open_ids"]) == {PACKAGES, ENVIRONMENT, TEST_FILE}
    assert result["stalls"] == {MERGE: 0, PACKAGES: 1, ENVIRONMENT: 0, TEST_FILE: 0}
    assert result["actions"] == {PACKAGES: "repair", ENVIRONMENT: "repair", TEST_FILE: "repair"}


@pytest.mark.parametrize(("rejected", "accepted"), [(ENVIRONMENT, TEST_FILE), (TEST_FILE, ENVIRONMENT)])
def test_keeps_the_same_dependency_stall_when_either_new_candidate_is_rejected(tmp_path, rejected, accepted):
    record = mixed_review()
    current = record["rounds"][-1]
    finding = next(item for item in current["candidates"] if item["id"] == rejected)
    finding.update(ruling="rejected", reason="An independent copy was verified")
    current["remaining"].remove(rejected)
    result = decision(tmp_path, record)
    assert result["stalls"] == {MERGE: 0, PACKAGES: 1, accepted: 0}
    assert result["actions"] == {PACKAGES: "repair", accepted: "repair"}
    assert result["closed_ids"] == [MERGE]


def test_accepts_a_complete_clean_eighth_round_and_reports_outstanding_work_on_a_blocked_eighth(tmp_path):
    rounds = [review(1, discovered=(PACKAGES,), remaining=(PACKAGES,))]
    rounds.extend(review(index, remaining=(PACKAGES,)) for index in range(2, 8))
    clean = decision(tmp_path, record_for(*rounds, review(8, attempted=(PACKAGES,), closed=(PACKAGES,))))
    assert clean["result"] == "pass"
    assert clean["round"] == 8
    assert not clean["can_review"]
    blocked = decision(tmp_path, record_for(*rounds, review(8, remaining=(PACKAGES,))))
    assert blocked["result"] == "blocked"
    assert blocked["round"] == 8
    assert blocked["pending_work"] == [PACKAGES]
    assert blocked["reasons"]
    assert not blocked["can_review"]
    assert blocked["actions"] == {}


def test_ends_an_explicit_single_review_with_its_findings_still_open(tmp_path):
    record = record_for(review(1, discovered=(PACKAGES,), remaining=(PACKAGES,)))
    record["assignment"]["mode"] = "single"
    result = decision(tmp_path, record)
    assert result["result"] == "fail"
    assert result["open_ids"] == [PACKAGES]
    assert not result["can_review"]
    assert result["actions"] == {}


def test_returns_the_same_reasons_counts_and_pending_actions_on_identical_redelivery(tmp_path):
    record = record_for(*stalled_reviews())
    original = decision(tmp_path, record)
    assert original["actions"] == {PACKAGES: "challenge"}
    assert original["round"] == 3
    assert original["stalls"] == {PACKAGES: 2}
    assert original["pending_work"] == [PACKAGES]
    assert original["reasons"]
    record["rounds"].append(record["rounds"][-1])
    assert decision(tmp_path, record) == original


def test_keeps_incomplete_work_pending_across_an_interrupted_confirmation(tmp_path):
    record = mixed_review()
    current = record["rounds"][-1]
    for field in ("ruling", "reason", "ruling_id", "ruling_round", "ruling_revision"):
        del current["candidates"][1][field]
    current["verdict"] = "pending"
    pending = decision(tmp_path, record)
    assert pending["result"] == "pending"
    assert not pending["can_review"]
    assert pending["actions"] == {}
    assert TEST_FILE in pending["pending_work"]
    assert pending["stalls"] == {MERGE: 0, PACKAGES: 0}
    assert decision(tmp_path, record) == pending
    current["verdict"] = "fail"
    assert_invalid(run_cli(tmp_path, record), "ruling")


@pytest.mark.parametrize("field", ["previous_verdict", "comparison", "evidence"])
def test_holds_a_resumed_review_when_its_previous_verdict_comparison_or_evidence_is_missing(tmp_path, field):
    record = follow_up()
    previous, current = record["rounds"]
    if field == "evidence":
        del previous["candidates"][0][field]
    else:
        del current[field]
    assert_invalid(run_cli(tmp_path, record), field)


@pytest.mark.parametrize("comparison", [None, "unknown", {}, " "])
def test_rejects_malformed_comparisons_on_resume(tmp_path, comparison):
    record = follow_up()
    record["rounds"][-1]["comparison"] = comparison
    assert_invalid(run_cli(tmp_path, record), "comparison")


@pytest.mark.parametrize("field", ["comparison", "verdict", "ruling"])
def test_rejects_duplicate_json_keys_even_inside_a_round_or_candidate(tmp_path, field):
    record = follow_up()
    raw = json.dumps(record).replace(f'"{field}":', f'"{field}": null, "{field}":', 1)
    assert_invalid(run_cli(tmp_path, record, raw=raw), field)


@pytest.mark.parametrize("source", ["checks", "specialists"])
def test_an_incomplete_earlier_result_cannot_be_bypassed_by_a_later_clean_round(tmp_path, source):
    record = follow_up()
    record["rounds"][0][source] = []
    assert_invalid(run_cli(tmp_path, record), source)


@pytest.mark.parametrize("verdict", ["pass", "blocked"])
def test_a_completed_verdict_of_pass_or_blocked_prevents_another_review_round(tmp_path, *, verdict):
    initial = review(1)
    initial["verdict"] = verdict
    extra = review(2)
    extra.update(previous_verdict=verdict, prior_revision=initial["revision"])
    assert_invalid(run_cli(tmp_path, record_for(initial, extra)), "verdict")


def test_an_earlier_defect_requires_an_explicit_outcome_even_when_another_repair_passes(tmp_path):
    record = mixed_review()
    current = record["rounds"][-1]
    current["remaining"].remove(PACKAGES)
    assert_invalid(run_cli(tmp_path, record), PACKAGES)


@pytest.mark.parametrize("handoff", ["challenge", "recovery"])
def test_a_handoff_cannot_erase_a_missing_earlier_check(tmp_path, handoff):
    rounds = stalled_reviews()
    rounds[-1]["challenges"] = [dict(challenge("accepted"), round=3, id=PACKAGES)]
    if handoff == "recovery":
        current = review(4, attempted=(PACKAGES,), remaining=(PACKAGES,))
        current["repairs"][PACKAGES] = challenge("accepted")["revised_approach"]
        current["recoveries"] = [dict(recovery("open"), round=4, attempts=3, id=PACKAGES)]
        rounds.append(current)
    record = record_for(*rounds)
    assert decision(tmp_path, record)["actions"] == {PACKAGES: "repair" if handoff == "challenge" else "recovery"}
    rounds[1]["checks"] = []
    assert_invalid(run_cli(tmp_path, record), "checks")


def test_help_explains_how_to_supply_independent_expectations(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), "--help"], cwd=tmp_path, text=True, capture_output=True)
    assert result.returncode == 0
    assert "--expected-assignment" in result.stdout
    assert "--actual-revision" in result.stdout


@pytest.mark.parametrize("raw", ["{", "[]", "null"])
def test_rejects_damaged_records_with_a_diagnostic(tmp_path, raw):
    result = run_cli(tmp_path, follow_up(), raw=raw)
    assert result.returncode == 1
    assert result.stderr.strip()
    assert "Traceback" not in result.stderr
    assert not result.stdout


def assert_refused(result: subprocess.CompletedProcess, key: str):
    if result.returncode:
        assert_invalid(result, key)
        return
    response = json.loads(result.stdout)
    assert response["result"] == "blocked", response
    assert not response["can_review"]
    assert response["actions"] == {}
    assert any(key in reason for reason in response["reasons"])


def test_a_pass_cannot_list_a_previously_closed_defect_as_remaining_without_evidence_of_return(tmp_path):
    initial = review(1, discovered=(MERGE, PACKAGES), remaining=(MERGE, PACKAGES))
    partial = review(2, attempted=(MERGE,), closed=(MERGE,), remaining=(PACKAGES,))
    final = review(3, attempted=(PACKAGES,), closed=(PACKAGES,))
    record = record_for(initial, partial, final)
    assert decision(tmp_path, record)["result"] == "pass"
    final["remaining"] = [MERGE]
    assert_refused(run_cli(tmp_path, record), MERGE)


@pytest.mark.parametrize("status", ["open", "pending"])
@pytest.mark.parametrize("resume", ["handoff", "interrupted", "unauthorized-closure"])
def test_recovery_prevents_a_normal_repair_and_approval_after_restart(tmp_path, status, resume):
    initial = review(1, discovered=(PACKAGES, MERGE), remaining=(PACKAGES, MERGE))
    mixed = review(2, attempted=(PACKAGES,), remaining=(PACKAGES, MERGE))
    mixed["recoveries"] = [dict(recovery(status), id=PACKAGES, round=2, attempts=1)]
    rounds = [initial, mixed]
    if resume == "interrupted":
        interrupted = review(3, attempted=(MERGE,), remaining=(PACKAGES,))
        interrupted.update(verdict="pending", checks=[], specialists=[])
        rounds.append(interrupted)
    if resume == "unauthorized-closure":
        rounds.append(review(3, attempted=(MERGE, PACKAGES), closed=(MERGE, PACKAGES)))
    result = run_cli(tmp_path, record_for(*rounds))
    if result.returncode or resume == "unauthorized-closure":
        assert_refused(result, PACKAGES)
        return
    response = json.loads(result.stdout)
    assert response["result"] in ("fail", "pending", "blocked"), response
    assert PACKAGES in response["open_ids"]
    assert response["actions"].get(PACKAGES) != "repair", response
    if response["can_review"]:
        assert response["actions"] == {PACKAGES: "recovery", MERGE: "repair"}
    else:
        assert response["actions"] == {}
        assert PACKAGES in response["pending_work"]


INVESTIGATE = "investigate"
RESERVE_REPAIR = "reserve_repair"
INVESTIGATOR = "installer-trace-reader"
CAUSE = "The batch environment drops the index override when creating the virtual environment"
CAUSAL_EVIDENCE = "Tracing the child process shows the package index disappears after exec"
FINAL_APPROACH = "Forward the selected package index to the installation subprocess"


def third_stall(index: int = 4) -> list[dict]:
    rounds = stalled_reviews()
    rounds[0]["candidates"][0]["aliases"] = [RENAMED]
    reassessment = dict(challenge(ACCEPTED), round=3, id=PACKAGES)
    rounds[-1]["challenges"] = [reassessment]
    rounds.extend(review(number, remaining=(PACKAGES,)) for number in range(4, index))
    stalled = review(index, attempted=(PACKAGES,), remaining=(PACKAGES,))
    stalled["repairs"][PACKAGES] = reassessment["revised_approach"]
    stalled["recoveries"] = [dict(
        recovery("open"), id=PACKAGES, attempts=3, round=index, revision=stalled["revision"],
    )]
    return [*rounds, stalled]


def confirmed_recovery(index: int = 4) -> list[dict]:
    rounds = third_stall(index)
    current = rounds[-1]
    current["recoveries"][0].update(
        investigator=INVESTIGATOR, cause=CAUSE, causal_evidence=CAUSAL_EVIDENCE, approach=FINAL_APPROACH,
        confirmation=dict(name=REVIEWER, revision=current["revision"], cause=CAUSE, evidence=CAUSAL_EVIDENCE),
        authorized=True, repair_reserved=False,
    )
    return rounds


def test_admits_the_revision_bound_stages_of_one_recovery_while_preserving_its_original_evidence(tmp_path):
    from review.history import InvalidHistory, validate_record

    rounds = third_stall()
    original = rounds[-1]["recoveries"][0]
    claimed = dict(original, investigator=INVESTIGATOR)
    confirmed = confirmed_recovery()[-1]["recoveries"][0]
    reserved = dict(confirmed, repair_reserved=True)
    record = record_for(*rounds)
    expected = record["assignment"]
    for stage in (original, claimed, confirmed, reserved):
        rounds[-1]["recoveries"] = [stage]
        result = run_cli(tmp_path, record)
        assert result.returncode == 0, (stage, result.stderr)
        saved = validate_record(deepcopy(record), expected_assignment=expected, actual_revision=expected["revision"])
        parsed, = saved.rounds[-1].recoveries
        for field, value in stage.items():
            assert getattr(parsed, field) == value, field
    held = json.loads(result.stdout)
    assert held["open_ids"] == [PACKAGES]
    assert held["actions"].get(PACKAGES) != REPAIR
    for changes in ({"authorized": 1}, {"repair_reserved": 1}, {"investigator": " "}, {"extra": True}):
        rounds[-1]["recoveries"] = [dict(reserved, **changes)]
        with pytest.raises(InvalidHistory):
            validate_record(record, expected_assignment=expected, actual_revision=expected["revision"])


def verified_repair(index: int) -> dict:
    current = review(index, attempted=(PACKAGES,), closed=(PACKAGES,))
    current["repairs"][PACKAGES] = FINAL_APPROACH
    return current


@pytest.mark.parametrize("identity", [REVIEWER, f"  {REVIEWER.upper()}  "])
def test_keeps_the_required_verifier_independent_of_the_investigation(tmp_path, identity):
    rounds = confirmed_recovery()
    entry = rounds[-1]["recoveries"][0]
    entry["confirmation"]["name"] = "index-auditor"
    entry["investigator"] = identity
    entry["repair_reserved"] = True
    assert_refused(run_cli(tmp_path, record_for(*rounds, verified_repair(5))), PACKAGES)
    entry["repair_reserved"] = False
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: RECOVERY}


@pytest.mark.parametrize("field", ["causal_evidence", "cause", "approach"])
def test_rejects_recycled_findings_diagnoses_and_repairs_across_defect_aliases(tmp_path, field):
    rounds = confirmed_recovery()
    entry = rounds[-1]["recoveries"][0]
    entry["id"] = RENAMED
    original = {
        "causal_evidence": rounds[0]["candidates"][0]["evidence"],
        "cause": rounds[2]["challenges"][0]["revised_diagnosis"],
        "approach": rounds[1]["repairs"][PACKAGES],
    }
    entry[field] = f"  {original[field]}  "
    entry["confirmation"].update(cause=entry["cause"], evidence=entry["causal_evidence"])
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: RECOVERY}
    entry["repair_reserved"] = True
    verification = verified_repair(5)
    verification["repairs"][PACKAGES] = entry["approach"]
    assert_refused(run_cli(tmp_path, record_for(*rounds, verification)), PACKAGES)


def test_preserves_the_claim_and_prior_evidence_as_the_same_recovery_advances_to_reservation():
    from review.history import InvalidHistory, require_continuity, validate_record

    previous = record_for(*third_stall())
    expected = previous["assignment"]
    claimed = deepcopy(previous)
    claimed["rounds"][-1]["recoveries"][0]["investigator"] = INVESTIGATOR
    confirmed = record_for(*confirmed_recovery())
    reserved = deepcopy(confirmed)
    reserved["rounds"][-1]["recoveries"][0]["repair_reserved"] = True
    rejected_updates = []
    for proposed in (claimed, confirmed, reserved):
        saved = validate_record(previous, expected_assignment=expected, actual_revision=expected["revision"])
        updated = validate_record(proposed, expected_assignment=expected, actual_revision=expected["revision"])
        try:
            require_continuity(previous=previous, history=proposed, saved=saved, proposed=updated)
        except InvalidHistory as error:
            rejected_updates.append(str(error))
        previous = proposed
    assert rejected_updates == []
    for change in ({"evidence": "A replacement trace"}, {"investigator": REVIEWER}, {"repair_reserved": False},
                   {"authorized": False}, {"approach": "Discard the entire environment"}, {"revision": FIRST_HEAD}):
        rewritten = deepcopy(reserved)
        rewritten["rounds"][-1]["recoveries"][0].update(change)
        saved = validate_record(reserved, expected_assignment=expected, actual_revision=expected["revision"])
        with pytest.raises(InvalidHistory):
            updated = validate_record(rewritten, expected_assignment=expected, actual_revision=expected["revision"])
            require_continuity(previous=reserved, history=rewritten, saved=saved, proposed=updated)


def test_reserves_one_investigation_per_original_defect_across_aliases_and_resume(tmp_path):
    rounds = third_stall()
    handoff = rounds[-1]["recoveries"][0]
    handoff["id"] = RENAMED
    record = record_for(*rounds)
    available = decision(tmp_path, record)
    assert available["actions"] == {PACKAGES: INVESTIGATE}
    assert available["stalls"] == {PACKAGES: 3}
    handoff["investigator"] = INVESTIGATOR
    claimed = decision(tmp_path, record)
    assert claimed["actions"] == {PACKAGES: RECOVERY}
    record["rounds"].append(rounds[-1])
    assert decision(tmp_path, record, stdin=True) == claimed
    resumed = review(5, remaining=(RENAMED,))
    assert decision(tmp_path, record_for(*rounds, resumed))["actions"] == {PACKAGES: RECOVERY}


def test_an_ambiguous_handoff_stays_on_hold_until_a_new_original_record_proves_eligibility(tmp_path):
    rounds = third_stall()
    handoff = rounds[-1]["recoveries"][0]
    revision = handoff.pop("revision")
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: RECOVERY}
    handoff["revision"] = revision
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: INVESTIGATE}
    handoff["status"] = "pending"
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: RECOVERY}


def test_only_a_third_stall_after_the_accepted_challenge_permits_an_investigation(tmp_path):
    rounds = third_stall()
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: INVESTIGATE}
    rounds[2]["challenges"] = []
    assert_refused(run_cli(tmp_path, record_for(*rounds)), PACKAGES)
    early = stalled_reviews()
    early[-1]["recoveries"] = [dict(recovery("open"), id=PACKAGES, round=3, attempts=3, revision=early[-1]["revision"])]
    assert decision(tmp_path, record_for(*early))["actions"] == {PACKAGES: RECOVERY}


def test_replaying_the_same_recovery_under_an_alias_cannot_renew_a_spent_reservation(tmp_path):
    rounds = confirmed_recovery()
    original = rounds[-1]["recoveries"][0]
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: RESERVE_REPAIR}
    original["repair_reserved"] = True
    replayed = review(5, remaining=(RENAMED,))
    replayed["recoveries"] = [dict(
        original, id=RENAMED, round=5, revision=replayed["revision"], repair_reserved=False,
        confirmation=dict(original["confirmation"], revision=replayed["revision"]),
    )]
    result = decision(tmp_path, record_for(*rounds, replayed))
    assert result["open_ids"] == [PACKAGES]
    assert result["actions"].get(PACKAGES) in (None, RECOVERY)
    assert_refused(run_cli(tmp_path, record_for(*rounds, replayed, verified_repair(6))), PACKAGES)


def test_unrelated_work_preserves_a_stalled_defect_but_cannot_move_the_reserved_repair_to_a_later_round(tmp_path):
    rounds = confirmed_recovery()
    rounds[-1]["recoveries"][0]["repair_reserved"] = True
    assert decision(tmp_path, record_for(*rounds, verified_repair(5)))["result"] == PASSED
    unrelated = review(5, discovered=(MERGE,), remaining=(MERGE, PACKAGES))
    saved = decision(tmp_path, record_for(*rounds, unrelated))
    assert saved["actions"] == {MERGE: REPAIR, PACKAGES: RECOVERY}
    late = review(6, attempted=(MERGE, PACKAGES), closed=(MERGE, PACKAGES))
    late["repairs"][PACKAGES] = FINAL_APPROACH
    assert_refused(run_cli(tmp_path, record_for(*rounds, unrelated, late)), PACKAGES)


def test_permits_one_authorized_repair_with_new_evidence_and_a_remaining_round(tmp_path):
    rounds = confirmed_recovery()
    handoff = rounds[-1]["recoveries"][0]
    record = record_for(*rounds)
    assert decision(tmp_path, record)["actions"] == {PACKAGES: RESERVE_REPAIR}
    assert_refused(run_cli(tmp_path, record_for(*rounds, verified_repair(5))), PACKAGES)
    handoff["repair_reserved"] = True
    reserved = decision(tmp_path, record)
    assert reserved["actions"] == {PACKAGES: RECOVERY}
    assert reserved["open_ids"] == [PACKAGES]
    assert reserved["result"] == FAILED
    assert decision(tmp_path, record, stdin=True) == reserved
    verified = decision(tmp_path, record_for(*rounds, verified_repair(5)))
    assert verified["result"] == PASSED
    assert verified["closed_ids"] == [PACKAGES]


@pytest.mark.parametrize(("changes", "confirmation_changes"), [
    pytest.param({"cause": " "}, {}, id="blank-cause"),
    pytest.param({"causal_evidence": " "}, {"evidence": " "}, id="blank-evidence"),
    pytest.param({"confirmation": None}, {}, id="no-confirmation"),
    pytest.param({}, {"name": INVESTIGATOR}, id="self-confirmed"),
    pytest.param({}, {"cause": "The package cache is stale"}, id="changed-cause"),
    pytest.param({}, {"evidence": "An unrelated trace"}, id="changed-evidence"),
    pytest.param({}, {"revision": FIRST_HEAD}, id="stale-confirmation"),
    pytest.param({"revision": FIRST_HEAD}, {}, id="stale-recovery"),
    pytest.param({"authorized": False}, {}, id="unauthorized"),
    pytest.param({"authorized": 1}, {}, id="unproven-authorization"),
    pytest.param({"approach": challenge(ACCEPTED)["revised_approach"]}, {}, id="repeated-approach"),
    pytest.param({"causal_evidence": recovery("open")["evidence"]}, {"evidence": recovery("open")["evidence"]},
                 id="old-evidence"),
])
def test_holds_incomplete_or_disputed_evidence_without_a_second_investigation(tmp_path, changes, confirmation_changes):
    rounds = confirmed_recovery()
    entry = rounds[-1]["recoveries"][0]
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: RESERVE_REPAIR}
    entry["confirmation"].update(confirmation_changes)
    entry.update(changes)
    result = run_cli(tmp_path, record_for(*rounds))
    if result.returncode:
        assert_invalid(result, PACKAGES)
        return
    held = json.loads(result.stdout)
    assert held["open_ids"] == [PACKAGES]
    assert held["actions"] in ({}, {PACKAGES: RECOVERY})
    assert held["result"] in (FAILED, BLOCKED)


@pytest.mark.parametrize("field", [
    "cause", "causal_evidence", "approach", "confirmation", "investigator", "authorized", "repair_reserved",
])
def test_holds_missing_evidence_without_another_investigation_or_repair(tmp_path, field):
    rounds = confirmed_recovery()
    entry = rounds[-1]["recoveries"][0]
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: RESERVE_REPAIR}
    del entry[field]
    held = decision(tmp_path, record_for(*rounds))
    assert held["open_ids"] == [PACKAGES]
    assert held["actions"] == {PACKAGES: RECOVERY}
    assert_refused(run_cli(tmp_path, record_for(*rounds, verified_repair(5))), PACKAGES)


def test_holds_missing_evidence_failed_repairs_and_recurrence_without_a_second_investigation(tmp_path):
    rounds = confirmed_recovery()
    handoff = rounds[-1]["recoveries"][0]
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: RESERVE_REPAIR}
    confirmation = handoff.pop("confirmation")
    assert decision(tmp_path, record_for(*rounds))["actions"] == {PACKAGES: RECOVERY}
    handoff.update(confirmation=confirmation, repair_reserved=True)
    failed = review(5, attempted=(PACKAGES,), remaining=(PACKAGES,))
    failed["repairs"][PACKAGES] = FINAL_APPROACH
    repeated = review(6, discovered=(PACKAGES,), remaining=(RENAMED,))
    repeated["candidates"][0].update(id=RENAMED, category="regression")
    repeated["recoveries"] = [dict(recovery("open"), round=6, id=RENAMED, attempts=3, revision=repeated["revision"])]
    resumed = decision(tmp_path, record_for(*rounds, failed, repeated))
    assert resumed["open_ids"] == [PACKAGES]
    assert resumed["actions"] == {PACKAGES: RECOVERY}
    assert_refused(run_cli(tmp_path, record_for(*rounds, failed, repeated, verified_repair(7))), PACKAGES)


def test_holds_a_failed_repair_without_a_second_investigation_or_another_repair(tmp_path):
    rounds = confirmed_recovery()
    rounds[-1]["recoveries"][0]["repair_reserved"] = True
    failed = review(5, attempted=(PACKAGES,), remaining=(PACKAGES,))
    failed["repairs"][PACKAGES] = FINAL_APPROACH
    rounds.append(failed)
    held = decision(tmp_path, record_for(*rounds))
    assert held["actions"] == {PACKAGES: RECOVERY}
    assert held["open_ids"] == [PACKAGES]
    assert_refused(run_cli(tmp_path, record_for(*rounds, verified_repair(6))), PACKAGES)


@pytest.mark.parametrize("problem", [
    "same-revision", "other-approach", "missing-check", "missing-specialist", "failed-check", "failed-specialist",
])
def test_requires_a_changed_revision_the_authorized_approach_and_complete_verification(tmp_path, problem):
    rounds = confirmed_recovery()
    rounds[-1]["recoveries"][0]["repair_reserved"] = True
    current = verified_repair(5)
    assert decision(tmp_path, record_for(*rounds, current))["result"] == PASSED
    if problem == "same-revision":
        current["revision"] = current["prior_revision"]
        for result in current["checks"] + current["specialists"]:
            result["revision"] = current["revision"]
    elif problem == "other-approach":
        current["repairs"][PACKAGES] = rounds[-1]["repairs"][PACKAGES]
    elif problem == "missing-check":
        current["checks"] = []
    elif problem == "missing-specialist":
        current["specialists"] = []
    elif problem == "failed-check":
        current["checks"][0]["outcome"] = FAILED
    else:
        current["specialists"][0]["outcome"] = FAILED
    result = decision(tmp_path, record_for(*rounds, current))
    assert result["result"] == BLOCKED
    assert result["open_ids"] == [PACKAGES]
    assert not result["closed_ids"]
    assert result["actions"] == {}


def test_holds_a_recurrence_under_an_alias_without_a_second_investigation(tmp_path):
    rounds = confirmed_recovery()
    rounds[-1]["recoveries"][0]["repair_reserved"] = True
    partial = review(5, attempted=(PACKAGES,), closed=(PACKAGES,), discovered=(MERGE,), remaining=(MERGE,))
    partial["repairs"][PACKAGES] = FINAL_APPROACH
    returned = review(6, attempted=(MERGE,), closed=(MERGE,), discovered=(PACKAGES,), remaining=(RENAMED,))
    returned["candidates"][0].update(id=RENAMED, category="regression")
    resumed = decision(tmp_path, record_for(*rounds, partial, returned))
    assert resumed["recurrences"][PACKAGES] == 1
    assert resumed["open_ids"] == [PACKAGES]
    assert resumed["actions"] == {PACKAGES: RECOVERY}


def test_allows_a_verified_clean_eighth_verdict_and_forbids_a_ninth_review(tmp_path):
    rounds = confirmed_recovery(7)
    rounds[-1]["recoveries"][0]["repair_reserved"] = True
    clean = decision(tmp_path, record_for(*rounds, verified_repair(8)))
    assert clean["result"] == PASSED
    assert clean["round"] == 8
    assert not clean["can_review"]
    failed = review(8, attempted=(PACKAGES,), remaining=(PACKAGES,))
    failed["repairs"][PACKAGES] = FINAL_APPROACH
    exhausted = decision(tmp_path, record_for(*rounds, failed))
    assert exhausted["result"] == BLOCKED
    assert exhausted["round"] == 8
    assert exhausted["open_ids"] == [PACKAGES]
    assert not exhausted["can_review"]
    assert exhausted["actions"] == {}
    ninth = decision(tmp_path, record_for(*rounds, failed, verified_repair(9)))
    assert ninth["result"] == BLOCKED
    assert ninth["open_ids"] == [PACKAGES]


def test_keeps_a_single_review_closed_and_rejects_a_repair_with_no_verification_round(tmp_path):
    single = record_for(review(1, discovered=(PACKAGES,), remaining=(PACKAGES,)))
    single["assignment"]["mode"] = "single"
    ended = decision(tmp_path, single)
    assert ended["round"] == 1
    assert not ended["can_review"]
    assert ended["actions"] == {}
    assert ended["open_ids"] == [PACKAGES]
    available = decision(tmp_path, record_for(*confirmed_recovery(7)))
    assert available["actions"] == {PACKAGES: RESERVE_REPAIR}
    exhausted = decision(tmp_path, record_for(*confirmed_recovery(8)))
    assert exhausted["result"] == BLOCKED
    assert not exhausted["can_review"]
    assert exhausted["actions"] == {}
    assert exhausted["open_ids"] == [PACKAGES]


def test_legacy_failures_consume_the_same_verification_allowance_when_review_resumes(tmp_path):
    record = record_for(*confirmed_recovery())
    record["legacy_attempts"] = [{"result": FAILED, "signature": f"install-attempt-{index}"} for index in range(3)]
    available = decision(tmp_path, record)
    assert available["round"] == 7
    assert available["actions"] == {PACKAGES: RESERVE_REPAIR}
    record["legacy_attempts"].append({"result": FAILED, "signature": "install-attempt-3"})
    exhausted = decision(tmp_path, record)
    assert exhausted["round"] == 8
    assert exhausted["result"] == BLOCKED
    assert exhausted["actions"] == {}
    assert not exhausted["can_review"]


def test_a_second_return_requires_a_different_approach_from_the_last_verified_repair(tmp_path):
    initial = review(1, discovered=(PACKAGES, MERGE), remaining=(PACKAGES, MERGE))
    first = review(2, attempted=(PACKAGES,), closed=(PACKAGES,), remaining=(MERGE,))
    returned = review(3, discovered=(PACKAGES,), remaining=(MERGE, PACKAGES))
    second = review(4, attempted=(PACKAGES,), closed=(PACKAGES,), remaining=(MERGE,))
    again = review(5, discovered=(PACKAGES,), remaining=(MERGE, PACKAGES))
    for current in (returned, again):
        current["candidates"][0]["category"] = "regression"
    reassessment = dict(challenge("accepted"), id=PACKAGES, round=5)
    again["challenges"] = [reassessment]
    record = record_for(initial, first, returned, second, again)
    permitted = decision(tmp_path, record)
    assert permitted["actions"] == {PACKAGES: "repair", MERGE: "repair"}
    assert permitted["stalls"][PACKAGES] == permitted["recurrences"][PACKAGES] == 2
    reassessment["revised_approach"] = second["repairs"][PACKAGES]
    assert decision(tmp_path, record)["actions"] == {PACKAGES: "challenge", MERGE: "repair"}


def test_a_first_review_can_authorize_repair_of_a_confirmed_unrelated_defect(tmp_path):
    current = review(1, discovered=(ENVIRONMENT,), remaining=(ENVIRONMENT,))
    current["candidates"][0]["category"] = "unrelated"
    result = decision(tmp_path, record_for(current))
    assert result["round"] == 1
    assert result["actions"] == {ENVIRONMENT: "repair"}


def cite_environment_failure(current):
    current["checks"][0].update(
        outcome=FAILED, evidence="The installer resolved the sibling environment", finding_ids=[ENVIRONMENT],
    )


@pytest.mark.parametrize("repeat", [False, True], ids=["first", "after-repair"])
def test_a_failed_check_can_cite_a_confirmed_unrelated_blocker_on_first_review(tmp_path, repeat):
    current = review(1, discovered=(ENVIRONMENT,), remaining=(ENVIRONMENT,))
    current["candidates"][0]["category"] = "unrelated"
    cite_environment_failure(current)
    rounds = [current]
    if repeat:
        following = review(2, attempted=(ENVIRONMENT,), remaining=(ENVIRONMENT,))
        cite_environment_failure(following)
        rounds.append(following)
    result = decision(tmp_path, record_for(*rounds))
    assert result["round"] == len(rounds)
    assert result["actions"] == {ENVIRONMENT: "repair"}
    assert result["stalls"] == {ENVIRONMENT: int(repeat)}


def after_legacy_repairs(*, remaining: tuple[str, ...] = ()) -> dict:
    repaired = (MERGE, PACKAGES)
    current = review(1, discovered=(ENVIRONMENT,), attempted=repaired, closed=repaired, remaining=remaining)
    current["candidates"][0]["category"] = "unrelated"
    record = record_for(current)
    record["legacy_attempts"] = [
        {"result": "fail", "review": {"head": FIRST_HEAD, "open": list(repaired), "resolved": []}},
    ]
    return record


def test_a_follow_up_can_pass_after_verified_legacy_repairs_despite_an_unrelated_finding(tmp_path):
    result = decision(tmp_path, after_legacy_repairs())
    assert result["round"] == 2
    assert result["result"] == "pass", result
    assert set(result["closed_ids"]) == {MERGE, PACKAGES}
    assert result["open_ids"] == []
    assert result["actions"] == {}


def test_a_follow_up_cannot_authorize_an_unrelated_repair_after_a_legacy_failure(tmp_path):
    record = after_legacy_repairs(remaining=(ENVIRONMENT,))
    assert_refused(run_cli(tmp_path, record), ENVIRONMENT)


@pytest.mark.parametrize("legacy", [False, True], ids=["follow-up", "legacy"])
def test_a_new_unrelated_finding_cannot_explain_a_failed_check_after_prior_reviews(tmp_path, legacy):
    record = after_legacy_repairs(remaining=(ENVIRONMENT,)) if legacy else with_finding("unrelated")
    current = record["rounds"][-1]
    current.update(remaining=[ENVIRONMENT], verdict=FAILED)
    cite_environment_failure(current)
    assert_refused(run_cli(tmp_path, record), ENVIRONMENT)


def test_a_verified_legacy_closure_counts_once_when_the_same_defect_returns(tmp_path):
    current = review(1, discovered=(PACKAGES,), remaining=(MERGE, PACKAGES))
    current["candidates"][0]["category"] = "regression"
    record = record_for(current)
    record["legacy_attempts"] = [
        {"result": "fail", "review": {"head": FIRST_HEAD, "open": [PACKAGES, MERGE], "resolved": []}},
        {"result": "fail", "review": {"head": SECOND_HEAD, "open": [MERGE], "resolved": [PACKAGES]}},
    ]
    result = decision(tmp_path, record)
    assert result["round"] == 3
    assert set(result["open_ids"]) == {MERGE, PACKAGES}
    assert result["closed_ids"] == []
    assert result["recurrences"] == {MERGE: 0, PACKAGES: 1}
    assert result["stalls"] == {MERGE: 0, PACKAGES: 1}
    assert result["actions"] == {MERGE: "repair", PACKAGES: "repair"}


@pytest.mark.parametrize("index,category", [(1, "suggestoin"), (2, "safety ")])
def test_rejects_unknown_or_padded_categories_before_deciding_whether_a_finding_blocks(tmp_path, index, category):
    record = with_finding("safety")
    record["rounds"][index - 1]["candidates"][0]["category"] = category
    assert_invalid(run_cli(tmp_path, record), "category")


def test_eight_completed_legacy_failures_explain_why_no_new_round_can_start(tmp_path):
    record = {"assignment": assignment(), "rounds": [], "legacy_attempts": [
        {"result": "fail", "review": {"head": f"{index:040x}", "open": [MERGE], "resolved": []}}
        for index in range(1, 9)
    ]}
    result = decision(tmp_path, record)
    assert result["result"] == "blocked", result
    assert result["round"] == 8
    assert result["pending_work"] and MERGE in result["pending_work"]
    assert not result["can_review"]
    assert result["actions"] == {}
    assert result["reasons"]


def test_an_approval_conflicting_with_a_confirmed_regression_names_the_blocker(tmp_path):
    record = with_finding("regression")
    record["rounds"][-1]["remaining"] = [ENVIRONMENT]
    result = decision(tmp_path, record)
    assert result["result"] == "blocked"
    assert not result["can_review"]
    assert result["actions"] == {}
    assert any(ENVIRONMENT in reason for reason in result["reasons"]), result


@pytest.mark.parametrize("arguments", [[], ["-"], ["--unknown"]])
def test_bad_arguments_report_a_diagnostic_on_stderr_and_exit_one(tmp_path, arguments):
    result = subprocess.run([sys.executable, str(SCRIPT), *arguments], cwd=tmp_path,
                            input="", text=True, capture_output=True)
    assert result.returncode == 1, result.stderr
    assert result.stderr.strip()
    assert "Traceback" not in result.stderr
    assert not result.stdout
