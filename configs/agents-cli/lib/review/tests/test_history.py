from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from review.history import History, InvalidHistory, validate_history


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
