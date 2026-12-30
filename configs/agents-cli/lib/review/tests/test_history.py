from copy import deepcopy
from pathlib import Path
import re
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from review.decisions import decide
from review.history import History, InvalidHistory, require_continuity, validate_history, validate_record


REVIEW_ID = "install-4"
FIRST_HEAD = "a" * 40
SECOND_HEAD = "b" * 40
DEPENDENCIES = "provisioned-dependency-omission"
INTEGRATION = "interrupted-fast-forward"
RENAMED = "batch-missing-packages"
REVIEWER = "harness-reviewer"
CHECK = "pytest"


def assignment(revision=FIRST_HEAD):
    return {
        "review_id": REVIEW_ID,
        "scope": "install.sh",
        "criteria": ["Install required packages in batch mode"],
        "reviewers": [REVIEWER],
        "checks": [CHECK],
        "mode": "automatic",
        "revision": revision,
        "base": "c" * 40,
    }


def candidate(defect_id):
    return {
        "id": defect_id,
        "aliases": [],
        "category": "requirement",
        "evidence": "install.sh skips packages in batch mode",
        "ruling": "confirmed",
        "reason": "Reproduced the missing dependencies on a clean machine",
    }


def first_round():
    return {
        "review_id": REVIEW_ID,
        "index": 1,
        "revision": FIRST_HEAD,
        "prior_revision": None,
        "previous_verdict": None,
        "comparison": "full",
        "verdict": "fail",
        "candidates": [candidate(DEPENDENCIES)],
        "attempted": [],
        "repairs": {},
        "closed": [],
        "remaining": [DEPENDENCIES],
        "specialists": [{
            "round": 1, "revision": FIRST_HEAD, "name": REVIEWER,
            "outcome": "fail", "evidence": "Batch install omits packages",
        }],
        "checks": [{
            "round": 1, "revision": FIRST_HEAD, "name": CHECK,
            "outcome": "pass", "evidence": "pytest log line 12",
        }],
        "challenges": [],
        "recoveries": [],
    }


def follow_up():
    previous = first_round()
    current = {
        **first_round(),
        "index": 2,
        "prior_revision": FIRST_HEAD,
        "previous_verdict": "fail",
        "revision": SECOND_HEAD,
        "comparison": "delta",
        "attempted": [DEPENDENCIES],
        "repairs": {DEPENDENCIES: "install.sh now calls install_packages"},
        "specialists": [],
        "checks": [],
        "verdict": "pending",
    }
    return {"assignment": assignment(SECOND_HEAD), "rounds": [previous, current]}


def test_only_an_explicit_empty_history_starts_a_new_assignment():
    record = {"assignment": assignment(), "rounds": []}
    history = validate_history(record, expected_assignment=assignment(), actual_revision=FIRST_HEAD)
    assert isinstance(history, History)
    assert history.rounds_spent == 0
    assert history.assignment.review_id == REVIEW_ID


@pytest.mark.parametrize("field", ["assignment", "rounds"])
def test_missing_saved_work_cannot_start_a_new_assignment(field):
    record = {"assignment": assignment(), "rounds": []}
    del record[field]
    with pytest.raises(InvalidHistory, match=field):
        validate_history(record, expected_assignment=assignment(), actual_revision=FIRST_HEAD)


@pytest.mark.parametrize("field,value", [
    ("review_id", "  "), ("scope", "other.sh"), ("criteria", []),
    ("reviewers", []), ("checks", []), ("mode", "unbounded"), ("base", ""),
])
def test_rejects_incomplete_or_unexpected_assignments(field, value):
    record = {"assignment": assignment(), "rounds": [first_round()]}
    record["assignment"][field] = value
    with pytest.raises(InvalidHistory, match=field):
        validate_history(record, expected_assignment=assignment(), actual_revision=FIRST_HEAD)


@pytest.mark.parametrize("identity", [" ", DEPENDENCIES, f" {DEPENDENCIES.upper()} "],
                         ids=["blank", "duplicate", "duplicate-after-normalization"])
def test_rejects_blank_or_duplicate_defect_identities(identity):
    review = first_round()
    review["candidates"].append(candidate(identity))
    with pytest.raises(InvalidHistory, match="(?i)blank|duplicate"):
        validate_history({"assignment": assignment(), "rounds": [review]},
                         expected_assignment=assignment(), actual_revision=FIRST_HEAD)


@pytest.mark.parametrize("repairs", [{}, {DEPENDENCIES: "  "}], ids=["missing", "blank"])
def test_rejects_missing_repairs_for_an_attempted_defect(repairs):
    record = follow_up()
    record["rounds"][1]["repairs"] = repairs
    with pytest.raises(InvalidHistory, match=DEPENDENCIES):
        validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)


@pytest.mark.parametrize("field,value", [
    ("verdict", "probably"), ("index", 3), ("index", True),
    ("review_id", "other-review"), ("prior_revision", "unknown"),
    ("previous_verdict", "pass"), ("revision", FIRST_HEAD),
])
def test_rejects_invalid_verdicts_gaps_and_mismatched_revisions(field, value):
    record = follow_up()
    record["rounds"][1][field] = value
    with pytest.raises(InvalidHistory, match=field):
        validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)


def test_rejects_a_saved_revision_that_differs_from_the_artifact():
    record = {"assignment": assignment(), "rounds": [first_round()]}
    with pytest.raises(InvalidHistory, match="revision"):
        validate_history(record, expected_assignment=assignment(), actual_revision=SECOND_HEAD)


def test_rejects_reordered_reviews():
    record = follow_up()
    record["rounds"].reverse()
    with pytest.raises(InvalidHistory, match="index"):
        validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)


def test_rejects_contradictory_duplicates_of_the_same_round():
    conflicting = {**first_round(), "verdict": "pending"}
    record = {"assignment": assignment(), "rounds": [first_round(), conflicting]}
    with pytest.raises(InvalidHistory, match="(?i)duplicate|conflict"):
        validate_history(record, expected_assignment=assignment(), actual_revision=FIRST_HEAD)


def history_error(record, revision):
    try:
        validate_history(record, expected_assignment=assignment(revision), actual_revision=revision)
    except InvalidHistory as error:
        return error
    return None


@pytest.mark.parametrize("number", [True, 1.0], ids=["boolean", "float"])
def test_rejects_a_redelivered_check_with_a_noninteger_round(number):
    repeated = first_round()
    repeated["checks"][0]["round"] = number
    record = {"assignment": assignment(), "rounds": [first_round(), repeated]}
    error = history_error(record, FIRST_HEAD)
    assert type(error) is InvalidHistory
    assert re.search("(?i)round|duplicate|conflict", str(error))


def test_an_identical_first_round_delivery_counts_once():
    record = {"assignment": assignment(), "rounds": [first_round(), first_round()]}
    history = validate_history(record, expected_assignment=assignment(), actual_revision=FIRST_HEAD)
    assert history.rounds_spent == len(history.rounds) == 1
    assert history.rounds[0].checks[0].round == 1


@pytest.mark.parametrize("source", ["checks", "specialists"])
def test_repeated_evidence_for_the_same_result_in_one_round_counts_once(source):
    current = first_round()
    record = {"assignment": assignment(), "rounds": [current]}
    original = validate_history(record, expected_assignment=assignment(), actual_revision=FIRST_HEAD)
    current[source].append(current[source][0].copy())
    repeated = validate_history(record, expected_assignment=assignment(), actual_revision=FIRST_HEAD)
    assert repeated == original


@pytest.mark.parametrize("source,outcome", [
    pytest.param("checks", "fail", id="check"),
    pytest.param("specialists", "pass", id="specialist"),
])
def test_conflicting_outcomes_for_the_same_result_in_one_round_are_rejected(*, source, outcome):
    current = first_round()
    current[source].append(dict(current[source][0], outcome=outcome))
    record = {"assignment": assignment(), "rounds": [current]}
    with pytest.raises(InvalidHistory, match=source):
        validate_history(record, expected_assignment=assignment(), actual_revision=FIRST_HEAD)


@pytest.mark.parametrize("source", ["specialists", "checks"])
@pytest.mark.parametrize("field,value", [("revision", SECOND_HEAD), ("round", 2), ("outcome", "maybe")])
def test_rejects_mismatched_or_unknown_results(source, field, value):
    review = first_round()
    review[source][0][field] = value
    with pytest.raises(InvalidHistory, match=field):
        validate_history({"assignment": assignment(), "rounds": [review]},
                         expected_assignment=assignment(), actual_revision=FIRST_HEAD)


def test_resuming_identical_deliveries_retains_pending_checks_and_evidence_without_mutation():
    record = follow_up()
    record["rounds"].append(deepcopy(record["rounds"][1]))
    original = deepcopy(record)
    history = validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)
    assert isinstance(history, History)
    assert history == validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)
    assert record == original
    assert history.rounds_spent == len(history.rounds) == 2
    assert history.rounds[0].checks[0].evidence == "pytest log line 12"
    assert history.rounds[1].verdict == "pending"
    assert not history.rounds[1].checks
    assert history.assignment.checks == (CHECK,)


def test_retains_prior_spending_when_older_evidence_cannot_establish_closure():
    attempts = [
        {"result": "fail", "signature": "integration failed before detailed reporting"},
        {"result": "fail", "review": {"head": FIRST_HEAD, "open": [DEPENDENCIES, INTEGRATION], "resolved": []}},
        {"result": "fail", "review": {"head": SECOND_HEAD, "open": ["sibling-link"], "resolved": [INTEGRATION]}},
    ]
    record = {"assignment": assignment(SECOND_HEAD), "rounds": [], "legacy_attempts": deepcopy(attempts)}
    history = validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)
    assert isinstance(history, History)
    assert history.rounds_spent == 3
    assert list(history.legacy_attempts) == attempts
    assert set(history.unresolved_legacy_ids) == {DEPENDENCIES, "sibling-link"}
    assert not history.rounds


def test_rejects_a_legacy_closure_without_a_changed_revision():
    attempts = [
        {"result": "fail", "review": {"head": FIRST_HEAD, "open": [DEPENDENCIES, INTEGRATION], "resolved": []}},
        {"result": "fail", "review": {"head": FIRST_HEAD, "open": [DEPENDENCIES], "resolved": [INTEGRATION]}},
    ]
    record = {"assignment": assignment(), "rounds": [], "legacy_attempts": attempts}
    with pytest.raises(InvalidHistory, match=INTEGRATION):
        validate_history(record, expected_assignment=assignment(), actual_revision=FIRST_HEAD)


@pytest.mark.parametrize("head", [
    FIRST_HEAD + " ", " " + FIRST_HEAD, FIRST_HEAD + "\n", FIRST_HEAD.upper(),
    FIRST_HEAD[:-1], FIRST_HEAD + "a", "g" * 40,
], ids=["trailing-space", "leading-space", "newline", "uppercase", "short", "long", "non-hex"])
def test_rejects_a_malformed_legacy_revision_used_to_claim_closure(head):
    attempts = [
        {"result": "fail", "review": {"head": FIRST_HEAD, "open": [DEPENDENCIES, INTEGRATION], "resolved": []}},
        {"result": "fail", "review": {"head": head, "open": [DEPENDENCIES], "resolved": [INTEGRATION]}},
    ]
    record = {"assignment": assignment(), "rounds": [], "legacy_attempts": attempts}
    error = history_error(record, FIRST_HEAD)
    assert type(error) is InvalidHistory
    assert re.search("(?i)head|revision", str(error))


@pytest.mark.parametrize("operation", ["attempted", "closed"])
@pytest.mark.parametrize("first_seen_now", [False, True], ids=["unknown", "new-candidate"])
def test_repairs_and_closures_require_an_earlier_defect(operation, first_seen_now):
    record = follow_up()
    current = record["rounds"][1]
    if first_seen_now:
        current["candidates"].append(candidate(INTEGRATION))
    current[operation].append(INTEGRATION)
    if operation == "attempted":
        current["repairs"][INTEGRATION] = "Resume interrupted integration"
    error = history_error(record, SECOND_HEAD)
    assert type(error) is InvalidHistory
    assert INTEGRATION in str(error)


def test_accepts_repairs_and_closures_for_prior_aliases_and_open_legacy_defects():
    record = follow_up()
    record["legacy_attempts"] = [
        {"result": "fail", "review": {"head": FIRST_HEAD, "open": [INTEGRATION], "resolved": []}},
    ]
    record["rounds"][0]["candidates"][0]["aliases"] = [RENAMED]
    current = record["rounds"][1]
    current["attempted"] = [RENAMED, INTEGRATION]
    current["repairs"] = {RENAMED: "Install packages in batch mode", INTEGRATION: "Resume interrupted integration"}
    current["closed"] = [RENAMED, INTEGRATION]
    current["remaining"] = []
    current["candidates"] = []
    history = validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)
    assert history.rounds[1].attempted == (DEPENDENCIES, INTEGRATION)
    assert history.rounds[1].closed == (DEPENDENCIES, INTEGRATION)
    assert history.rounds[0].remaining == (DEPENDENCIES,)
    assert history.legacy_attempts[0]["review"]["open"] == [INTEGRATION]


def challenge(decision):
    return {
        "id": DEPENDENCIES, "round": 2, "reason": "Batch installs still omit packages",
        "prior_diagnosis": "The package list is empty", "revised_diagnosis": "The batch option skips installation",
        "revised_approach": "Run installation before the batch exit", "decision": decision,
        "decision_reason": "Compared the interactive and batch traces",
    }


def recovery(status):
    return {
        "id": DEPENDENCIES, "round": 2, "status": status, "attempts": 1,
        "evidence": "Clean install still lacks dependencies", "reason": "Investigate batch mode separately",
    }


@pytest.mark.parametrize("source,entry,field", [
    ("challenges", challenge("accpeted"), "decision"),
    ("recoveries", recovery("opne"), "status"),
])
def test_rejects_misspelled_challenge_decisions_and_recovery_statuses(source, entry, field):
    record = follow_up()
    record["rounds"][1][source] = [entry]
    error = history_error(record, SECOND_HEAD)
    assert type(error) is InvalidHistory
    assert field in str(error)


@pytest.mark.parametrize("decision", ["accepted", "rejected", "pending"])
def test_preserves_supported_challenge_decisions(decision):
    record = follow_up()
    record["rounds"][1]["challenges"] = [challenge(decision)]
    history = validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)
    assert history.rounds[1].challenges[0].decision == decision


@pytest.mark.parametrize("status", ["open", "pending"])
def test_preserves_supported_recovery_statuses(status):
    record = follow_up()
    record["rounds"][1]["recoveries"] = [recovery(status)]
    history = validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)
    assert history.rounds[1].recoveries[0].status == status


@pytest.mark.parametrize("references", [
    {"remaining": [DEPENDENCIES, "orphan"]},
    {"challenges": [{**challenge("accepted"), "id": "orphan"}]},
    {"recoveries": [{**recovery("open"), "id": "orphan"}]},
], ids=["remaining", "challenge", "recovery"])
def test_rejects_references_to_defects_missing_from_all_rounds_so_far(references):
    record = follow_up()
    record["rounds"][1].update(references)
    error = history_error(record, SECOND_HEAD)
    assert type(error) is InvalidHistory
    assert "orphan" in str(error)


def test_remaining_defects_challenges_and_recoveries_accept_prior_aliases_and_new_candidates():
    record = follow_up()
    record["rounds"][0]["candidates"][0]["aliases"] = [RENAMED]
    current = record["rounds"][1]
    current["candidates"] = [candidate(INTEGRATION)]
    current["remaining"] = [RENAMED, INTEGRATION]
    current["challenges"] = [{**challenge("pending"), "id": key} for key in current["remaining"]]
    current["recoveries"] = [{**recovery("open"), "id": key} for key in current["remaining"]]
    history = validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)
    review = history.rounds[1]
    assert set(review.remaining) == {DEPENDENCIES, INTEGRATION}
    assert {entry.id for entry in review.challenges} == {DEPENDENCIES, INTEGRATION}
    assert {entry.id for entry in review.recoveries} == {DEPENDENCIES, INTEGRATION}


def test_preserves_the_exact_submitted_alias_or_original_id_alongside_the_canonical_defect():
    submissions = []
    for submitted_id in (f" {RENAMED.upper()} ", DEPENDENCIES):
        record = follow_up()
        record["rounds"][0]["candidates"][0]["aliases"] = [RENAMED]
        record["rounds"][1]["candidates"] = [candidate(submitted_id)]
        history = validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)
        reported = history.rounds[1].candidates[0]
        submissions.append((reported.id, getattr(reported, "submitted_id", None)))
    assert submissions == [(DEPENDENCIES, f" {RENAMED.upper()} "), (DEPENDENCIES, DEPENDENCIES)]


def test_merges_a_verified_alias_without_losing_the_earlier_defect_history():
    record = follow_up()
    current = record["rounds"][1]
    current["candidates"][0].update(aliases=[RENAMED], reason="Same missing packages under the renamed batch option")
    current["remaining"] = [RENAMED]
    original = deepcopy(record)
    history = validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)
    assert isinstance(history, History)
    assert history.canonical_ids[RENAMED] == DEPENDENCIES
    assert history.rounds[0].candidates[0].id == DEPENDENCIES
    assert history.rounds[1].remaining == (DEPENDENCIES,)
    assert history.rounds[1].repairs[DEPENDENCIES] == "install.sh now calls install_packages"
    assert record == original


def test_rejects_an_alias_claimed_by_two_defects():
    record = follow_up()
    current = record["rounds"][1]
    current["candidates"][0]["aliases"] = [RENAMED]
    current["candidates"].append({**candidate(INTEGRATION), "aliases": [RENAMED]})
    current["remaining"].append(INTEGRATION)
    with pytest.raises(InvalidHistory, match=RENAMED):
        validate_history(record, expected_assignment=assignment(SECOND_HEAD), actual_revision=SECOND_HEAD)


FAILED = "fail"
PASSED = "pass"
BLOCKED = "blocked"
PENDING = "pending"
INSTALL_FAILURE = "pytest test_batch_install failed because curl was missing"


def confirmed_candidate(key: str) -> dict:
    return dict(candidate(key), ruling_id=key, ruling_revision=FIRST_HEAD, ruling_round=1)


def failed_install_review() -> dict:
    current = first_round()
    current.update(scope=assignment()["scope"], criteria=assignment()["criteria"], candidates=[confirmed_candidate(DEPENDENCIES)])
    current["checks"][0].update(outcome=FAILED, evidence=INSTALL_FAILURE, finding_ids=[DEPENDENCIES])
    return {"assignment": assignment(), "rounds": [current]}


def saved_review(record: dict) -> History:
    expected = assignment(record["assignment"]["revision"])
    return validate_record(record, expected_assignment=expected, actual_revision=expected["revision"])


def after_install_repair() -> dict:
    record = follow_up()
    record["rounds"][0] = failed_install_review()["rounds"][0]
    current = record["rounds"][1]
    current.update(scope=assignment()["scope"], criteria=assignment()["criteria"])
    current.update(verdict=PASSED, candidates=[], remaining=[], closed=[DEPENDENCIES])
    for source in ("checks", "specialists"):
        result = first_round()[source][0]
        result.update(round=2, revision=SECOND_HEAD, outcome=PASSED, evidence="Batch install includes curl")
        current[source].append(result)
    return record


def assert_repair_held(record: dict) -> None:
    try:
        decision = decide(saved_review(record))
    except InvalidHistory:
        return
    assert decision.result == BLOCKED
    assert not decision.can_review
    assert decision.actions == {}


def test_a_measured_failure_linked_to_confirmed_blockers_permits_bounded_repair_and_preserves_failed_evidence():
    record = failed_install_review()
    current = record["rounds"][0]
    current["candidates"][0]["aliases"] = [RENAMED]
    current["checks"][0]["finding_ids"] = [RENAMED]
    history = saved_review(record)
    decision = decide(history)
    assert decision.result == FAILED
    assert decision.can_review
    assert decision.actions == {DEPENDENCIES: "repair"}
    check = history.rounds[0].checks[0]
    assert check.outcome == FAILED
    assert check.evidence == INSTALL_FAILURE
    assert check.finding_ids == (DEPENDENCIES,)


@pytest.mark.parametrize("ids", [
    pytest.param([], id="empty"),
    pytest.param(None, id="null"),
    pytest.param(DEPENDENCIES, id="scalar"),
    pytest.param([" "], id="blank"),
    pytest.param([DEPENDENCIES, INTEGRATION], id="fabricated"),
    pytest.param([DEPENDENCIES, DEPENDENCIES], id="duplicate"),
    pytest.param([DEPENDENCIES, f" {RENAMED.upper()} "], id="same-blocker-under-alias"),
])
def test_rejects_malformed_or_unknown_failure_links(ids):
    record = failed_install_review()
    current = record["rounds"][0]
    current["candidates"][0]["aliases"] = [RENAMED]
    current["checks"][0]["finding_ids"] = ids
    with pytest.raises(InvalidHistory):
        saved_review(record)


def test_rejects_conflicting_explanations_for_the_same_measurement():
    record = failed_install_review()
    current = record["rounds"][0]
    current["candidates"].append(confirmed_candidate(INTEGRATION))
    current["remaining"].append(INTEGRATION)
    current["checks"].append(dict(current["checks"][0], finding_ids=[INTEGRATION]))
    with pytest.raises(InvalidHistory):
        saved_review(record)


@pytest.mark.parametrize("change", [
    pytest.param({"ruling": "rejected"}, id="rejected"),
    pytest.param({"ruling": "duplicate"}, id="duplicate"),
    pytest.param({"ruling_round": 2}, id="wrong-round"),
    pytest.param({"ruling_revision": SECOND_HEAD}, id="stale"),
    pytest.param({"ruling_id": DEPENDENCIES}, id="unrelated-ruling"),
    pytest.param({"category": "suggestion"}, id="advisory"),
])
def test_each_failure_link_requires_its_own_confirmed_blocker(change):
    record = failed_install_review()
    current = record["rounds"][0]
    current["candidates"].append({**confirmed_candidate(INTEGRATION), **change})
    current["checks"][0]["finding_ids"].append(INTEGRATION)
    assert_repair_held(record)


@pytest.mark.parametrize("outcome", [None, PENDING, BLOCKED, "baseline", FAILED], ids=[
    "missing", "pending", "blocked", "baseline", "unexplained-failure",
])
def test_one_explained_failure_cannot_cover_another_required_check(outcome):
    record = failed_install_review()
    record["assignment"]["checks"].append("install-smoke")
    if outcome:
        measured = record["rounds"][0]["checks"][0]
        record["rounds"][0]["checks"].append({
            "name": "install-smoke", "outcome": outcome, "evidence": DEPENDENCIES,
            "round": measured["round"], "revision": measured["revision"],
        })
    assert_repair_held(record)


def test_only_fresh_checks_closures_and_review_after_repair_allow_approval():
    record = after_install_repair()
    try:
        history = saved_review(record)
    except InvalidHistory as error:
        pytest.fail(f"A fully attributed failure must allow a fresh review after repair: {error}")
    decision = decide(history)
    assert decision.result == PASSED
    assert decision.closed_ids == (DEPENDENCIES,)
    assert history.rounds[0].checks[0].outcome == FAILED
    assert history.rounds[0].checks[0].evidence == INSTALL_FAILURE
    assert history.rounds[1].checks[0].outcome == PASSED


@pytest.mark.parametrize("change", [
    pytest.param({"checks": []}, id="missing-check"),
    pytest.param({"specialists": []}, id="missing-review"),
    pytest.param({"closed": [], "remaining": [DEPENDENCIES]}, id="unclosed"),
    pytest.param({"checks": first_round()["checks"]}, id="stale-check"),
    pytest.param({"checks": failed_install_review()["rounds"][0]["checks"]}, id="stale-failure"),
])
def test_incomplete_reverification_after_repair_cannot_earn_approval(change):
    record = after_install_repair()
    record["rounds"][1].update(change)
    assert_repair_held(record)


def test_a_measured_failure_cannot_approve_the_repair_that_claims_to_close_its_blocker():
    record = after_install_repair()
    record["rounds"][1]["checks"][0].update(outcome=FAILED, finding_ids=[DEPENDENCIES])
    assert_repair_held(record)


def repeated_install_failure() -> dict:
    record = after_install_repair()
    current = record["rounds"][1]
    current.update(verdict=FAILED, remaining=[DEPENDENCIES], closed=[])
    current["checks"][0].update(outcome=FAILED, finding_ids=[DEPENDENCIES], evidence=INSTALL_FAILURE)
    current["specialists"][0].update(outcome=FAILED, evidence="Batch install still omits curl")
    return record


def test_an_attempted_repair_that_fails_again_counts_one_stall_without_a_new_confirmation():
    record = repeated_install_failure()
    try:
        history = saved_review(record)
    except InvalidHistory as error:
        pytest.fail(f"The measured repeat failure must count as a repair attempt: {error}")
    decision = decide(history)
    assert decision.result == FAILED
    assert decision.stalls == {DEPENDENCIES: 1}
    assert decision.actions == {DEPENDENCIES: "challenge"}


@pytest.mark.parametrize("change", [
    pytest.param({"attempted": [], "repairs": {}}, id="no-repair"),
    pytest.param({"closed": [DEPENDENCIES], "remaining": []}, id="closed"),
    pytest.param({"candidates": [dict(candidate(DEPENDENCIES), ruling="rejected", ruling_id=DEPENDENCIES,
                                      ruling_round=2, ruling_revision=SECOND_HEAD)]}, id="disputed"),
])
def test_a_prior_confirmation_cannot_explain_an_untouched_closed_or_disputed_failure(change):
    record = repeated_install_failure()
    record["rounds"][1].update(change)
    assert_repair_held(record)


def test_a_linked_failure_spends_the_last_available_round():
    record = failed_install_review()
    record["legacy_attempts"] = [{"result": FAILED, "signature": f"batch failure {i}"} for i in range(3)]
    decision = decide(saved_review(record))
    assert decision.round == 4
    assert decision.result == BLOCKED
    assert not decision.can_review
    assert not decision.actions


def test_a_pending_check_can_finish_with_a_measured_failure_and_its_confirmed_blocker():
    completed = failed_install_review()
    previous = deepcopy(completed)
    current = previous["rounds"][0]
    current["verdict"] = PENDING
    current["checks"][0].pop("finding_ids")
    current["checks"][0].update(outcome=PENDING, evidence="Waiting for batch install")
    history = saved_review(completed)
    require_continuity(previous=previous, history=completed, saved=saved_review(previous), proposed=history)
    assert decide(history).result == FAILED


@pytest.mark.parametrize("change", [
    pytest.param({"evidence": "Replaced log"}, id="evidence"),
    pytest.param({"outcome": PASSED}, id="outcome"),
    pytest.param({"finding_ids": [INTEGRATION]}, id="attribution"),
])
def test_a_saved_failure_keeps_its_measurement_and_attribution_on_the_same_revision(change):
    previous = failed_install_review()
    current = previous["rounds"][0]
    current["candidates"].append(confirmed_candidate(INTEGRATION))
    current["remaining"].append(INTEGRATION)
    saved = saved_review(previous)
    proposed = deepcopy(previous)
    proposed["rounds"][0]["checks"][0].update(change)
    with pytest.raises(InvalidHistory):
        require_continuity(previous=previous, history=proposed, saved=saved, proposed=saved_review(proposed))
