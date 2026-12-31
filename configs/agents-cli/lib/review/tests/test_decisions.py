from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from review.decisions import Decision, decide
from review.history import validate_history
from review.tests.test_history import assignment, candidate, challenge, first_round, recovery


PACKAGES = "provisioned-dependency-omission"
MERGE = "interrupted-fast-forward"
ENVIRONMENT = "static-venv-sibling-link"
TEST_FILE = "sibling-test-file-alias"
BATCH = "batch-missing-packages"
REPAIR = "repair"
CHALLENGE = "challenge"
RECOVERY = "recovery"
ACCEPTED = "accepted"
PASSED = "pass"
FAILED = "fail"
PENDING = "pending"
BLOCKED = "blocked"
EVIDENCE = {
    PACKAGES: "A batch installation on a clean machine lacks pytest",
    MERGE: "Restarting a cancelled fast-forward loses the previous head",
    ENVIRONMENT: "The virtual environment symlink resolves into the sibling checkout",
    TEST_FILE: "The copied test file shares an inode with the original",
}
REPAIRS = {
    PACKAGES: "Restore the default package list in the installer",
    BATCH: "Run package installation before returning from batch mode",
    MERGE: "Save the previous head before starting integration",
    ENVIRONMENT: "Recreate the virtual environment inside the checkout",
    TEST_FILE: "Copy the test file without a hard link",
}


def review(index: int, *, discovered: tuple[str, ...] = (), remaining: tuple[str, ...] = (),
           attempted: tuple[str, ...] = (), closed: tuple[str, ...] = ()) -> dict:
    current = first_round()
    revision = f"{index:040x}"
    current.update(
        index=index, revision=revision, prior_revision=f"{index - 1:040x}" if index > 1 else None,
        previous_verdict=FAILED if index > 1 else None,
        verdict=FAILED if remaining else PASSED,
        candidates=[dict(candidate(key), evidence=EVIDENCE[key], reason=EVIDENCE[key]) for key in discovered],
        attempted=list(attempted), repairs={key: REPAIRS[key] for key in attempted},
        closed=list(closed), remaining=list(remaining),
    )
    for result in current["specialists"] + current["checks"]:
        result.update(round=index, revision=revision)
    current["specialists"][0].update(
        outcome=current["verdict"],
        evidence="Verified closures and reproduced remaining defects" if remaining else "Clean install verified",
    )
    return current


def replay(rounds: list[dict], *, mode: str = "automatic") -> Decision:
    revision = rounds[-1]["revision"]
    expected = dict(assignment(revision), mode=mode)
    record = {"assignment": expected, "rounds": rounds}
    history = validate_history(record, expected_assignment=expected, actual_revision=revision)
    return decide(history)


def stalled_reviews() -> list[dict]:
    return [
        review(1, discovered=(PACKAGES,), remaining=(PACKAGES,)),
        review(2, attempted=(PACKAGES,), remaining=(PACKAGES,)),
    ]


def test_starts_each_accepted_defect_at_zero_and_charges_only_the_attempted_partial_repair():
    initial = review(1, discovered=(MERGE, PACKAGES), remaining=(MERGE, PACKAGES))
    partial = review(2, discovered=(ENVIRONMENT, TEST_FILE), attempted=(MERGE, PACKAGES),
                     closed=(MERGE,), remaining=(PACKAGES, ENVIRONMENT, TEST_FILE))
    untouched = review(3, attempted=(TEST_FILE,), closed=(TEST_FILE,), remaining=(PACKAGES, ENVIRONMENT))
    assert replay([initial]).stalls == {MERGE: 0, PACKAGES: 0}
    mixed = replay([initial, partial])
    assert mixed.stalls == {MERGE: 0, PACKAGES: 1, ENVIRONMENT: 0, TEST_FILE: 0}
    assert set(mixed.open_ids) == {PACKAGES, ENVIRONMENT, TEST_FILE}
    assert set(mixed.closed_ids) == {MERGE}
    assert replay([initial, partial, untouched]).stalls == mixed.stalls


def test_only_verified_complete_repairs_close_and_reset_a_defect():
    initial = review(1, discovered=(MERGE, PACKAGES), remaining=(MERGE, PACKAGES))
    partial = review(2, attempted=(PACKAGES,), remaining=(MERGE, PACKAGES))
    complete = review(3, attempted=(PACKAGES,), closed=(PACKAGES,), remaining=(MERGE,))
    partial["challenges"] = [dict(challenge(ACCEPTED), id=PACKAGES)]
    complete["repairs"][PACKAGES] = challenge(ACCEPTED)["revised_approach"]
    decision = replay([initial, partial, complete])
    assert set(decision.closed_ids) == {PACKAGES}
    assert set(decision.open_ids) == {MERGE}
    assert decision.stalls == {PACKAGES: 0, MERGE: 0}


def test_omitting_an_unattempted_defect_cannot_earn_approval():
    initial = review(1, discovered=(MERGE, PACKAGES), remaining=(MERGE, PACKAGES))
    incomplete = review(2, attempted=(MERGE,), closed=(MERGE,))
    decision = replay([initial, incomplete])
    assert set(decision.open_ids) == {PACKAGES}
    assert decision.result != PASSED
    assert decision.stalls.get(PACKAGES) == 0


def test_a_returning_defect_keeps_its_identity_and_recurrence_stalls_after_reclosure():
    initial = review(1, discovered=(PACKAGES,), remaining=(PACKAGES,))
    initial["candidates"][0]["aliases"] = [BATCH]
    complete = review(2, attempted=(PACKAGES,), closed=(PACKAGES,), discovered=(MERGE,), remaining=(MERGE,))
    returns = review(3, attempted=(MERGE,), closed=(MERGE,), discovered=(PACKAGES,), remaining=(BATCH,))
    returns["candidates"][0].update(id=BATCH, category="regression")
    repaired = review(4, attempted=(BATCH,), closed=(BATCH,))
    rounds = [initial, complete, returns]
    reopened = replay(rounds)
    assert set(reopened.open_ids) == {PACKAGES}
    assert reopened.stalls.get(PACKAGES) == 1
    assert reopened.recurrences.get(PACKAGES) == 1
    assert reopened.actions == {PACKAGES: CHALLENGE}
    returns["challenges"] = [dict(challenge(ACCEPTED), round=3, id=BATCH)]
    repaired["repairs"][BATCH] = challenge(ACCEPTED)["revised_approach"]
    resolved = replay([*rounds, repaired])
    assert set(resolved.closed_ids) == {MERGE, PACKAGES}
    assert resolved.stalls.get(PACKAGES) == 1
    assert resolved.recurrences.get(PACKAGES) == 1
    assert resolved.result == PASSED


def test_a_failed_repair_on_unchanged_content_counts_once_per_fresh_review():
    initial, first = stalled_reviews()
    first["challenges"] = [dict(challenge(ACCEPTED), id=PACKAGES)]
    second = review(3, attempted=(PACKAGES,), remaining=(PACKAGES,))
    second["repairs"][PACKAGES] = challenge(ACCEPTED)["revised_approach"]
    second["revision"] = first["revision"]
    for result in second["specialists"] + second["checks"]:
        result["revision"] = first["revision"]
    delivered = replay([initial, first, first])
    assert delivered.stalls == {PACKAGES: 1}
    assert delivered.round == 2
    fresh = replay([initial, first, first, second])
    assert fresh.stalls == {PACKAGES: 2}
    assert fresh.round == 3


def test_one_stall_requires_a_new_diagnosis_before_the_next_repair():
    rounds = stalled_reviews()
    assert replay(rounds[:1]).actions == {PACKAGES: REPAIR}
    assert replay(rounds).actions == {PACKAGES: CHALLENGE}


@pytest.mark.parametrize("decision", ["rejected", PENDING])
def test_an_unaccepted_reassessment_blocks_a_second_repair(decision: str):
    rounds = stalled_reviews()
    rounds[-1]["challenges"] = [dict(challenge(decision), round=2, id=PACKAGES)]
    assert replay(rounds).actions == {PACKAGES: CHALLENGE}


def test_an_unapproved_second_repair_cannot_clear_the_challenge_by_claiming_success():
    rounds = stalled_reviews()
    rounds.append(review(3, attempted=(PACKAGES,), closed=(PACKAGES,)))
    decision = replay(rounds)
    assert set(decision.open_ids) == {PACKAGES}
    assert decision.result != PASSED
    assert decision.actions.get(PACKAGES) != REPAIR
    assert decision.reasons


def test_accepting_a_changed_diagnosis_and_approach_only_permits_that_defects_second_repair():
    rounds = [review(1, discovered=(MERGE, PACKAGES), remaining=(MERGE, PACKAGES))]
    rounds.append(review(2, attempted=(MERGE, PACKAGES), remaining=(MERGE, PACKAGES)))
    rounds[-1]["challenges"] = [dict(challenge(ACCEPTED), round=2, id=PACKAGES)]
    decision = replay(rounds)
    assert decision.actions == {PACKAGES: REPAIR, MERGE: CHALLENGE}
    assert decision.stalls == {PACKAGES: 1, MERGE: 1}
    successful = review(3, attempted=(PACKAGES,), closed=(PACKAGES,), remaining=(MERGE,))
    successful["repairs"][PACKAGES] = challenge(ACCEPTED)["revised_approach"]
    assert set(replay([*rounds, successful]).closed_ids) == {PACKAGES}


def test_the_original_repair_cannot_close_a_defect_after_accepting_a_new_approach():
    rounds = stalled_reviews()
    rounds[-1]["challenges"] = [dict(challenge(ACCEPTED), round=2, id=PACKAGES)]
    rounds.append(review(3, attempted=(PACKAGES,), closed=(PACKAGES,)))
    decision = replay(rounds)
    assert decision.result == BLOCKED
    assert decision.open_ids == (PACKAGES,)
    assert decision.closed_ids == ()
    assert decision.actions == {}


@pytest.mark.parametrize("unchanged", ["revised_diagnosis", "revised_approach"])
def test_an_accepted_label_cannot_substitute_for_a_changed_diagnosis_and_approach(unchanged: str):
    rounds = stalled_reviews()
    entry = dict(challenge(ACCEPTED), round=2, id=PACKAGES)
    entry[unchanged] = entry["prior_diagnosis"] if unchanged == "revised_diagnosis" else REPAIRS[PACKAGES]
    rounds[-1]["challenges"] = [entry]
    assert replay(rounds).actions == {PACKAGES: CHALLENGE}


def test_the_second_stall_routes_only_that_defect_to_recovery_and_preserves_it_on_resume():
    rounds = stalled_reviews()
    rounds[-1]["challenges"] = [dict(challenge(ACCEPTED), round=2, id=PACKAGES)]
    second = review(3, attempted=(PACKAGES,), remaining=(PACKAGES, MERGE), discovered=(MERGE,))
    second["repairs"][PACKAGES] = challenge(ACCEPTED)["revised_approach"]
    rounds.append(second)
    decision = replay(rounds)
    assert decision.actions == {PACKAGES: RECOVERY, MERGE: REPAIR}
    assert decision.stalls == {PACKAGES: 2, MERGE: 0}
    second["recoveries"] = [dict(recovery("open"), round=3, attempts=2, id=PACKAGES)]
    independent = review(4, attempted=(MERGE,), closed=(MERGE,), remaining=(PACKAGES,))
    resumed = replay([*rounds, independent])
    assert resumed.actions == {}
    assert set(resumed.open_ids) == {PACKAGES}
    assert resumed.result == BLOCKED


def test_parallel_reviews_and_their_confirmations_count_once():
    current = review(1, discovered=(PACKAGES, MERGE), remaining=(PACKAGES, MERGE))
    other = "correctness-reviewer"
    current["specialists"].append(dict(current["specialists"][0], name=other, evidence=EVIDENCE[MERGE]))
    expected = assignment(current["revision"])
    expected["reviewers"].append(other)
    record = {"assignment": expected, "rounds": [current, current]}
    history = validate_history(record, expected_assignment=expected, actual_revision=current["revision"])
    decision = decide(history)
    assert decision.round == 1
    assert decision.stalls == {PACKAGES: 0, MERGE: 0}
    assert decision.can_review


def test_review_four_is_allowed_after_three_but_progress_never_allows_a_fifth():
    rounds = [review(1, discovered=(PACKAGES, MERGE), remaining=(PACKAGES, MERGE))]
    for index in range(2, 4):
        rounds.append(review(index, remaining=(PACKAGES, MERGE)))
    third = replay(rounds)
    assert third.round == 3
    assert third.can_review
    assert third.actions.get(MERGE) == REPAIR
    fourth = review(4, attempted=(MERGE,), closed=(MERGE,), remaining=(PACKAGES,))
    terminal = replay([*rounds, fourth])
    assert terminal.round == 4
    assert not terminal.can_review
    assert set(terminal.open_ids) == {PACKAGES}
    assert terminal.actions.get(PACKAGES) != REPAIR
    assert terminal.result != PASSED
    assert terminal.result == BLOCKED
    assert terminal.reasons
    assert terminal.pending_work == (PACKAGES,)
    fifth = review(5, remaining=(PACKAGES,))
    fifth.update(verdict=PENDING, specialists=[], checks=[])
    over_budget = replay([*rounds, fourth, fifth])
    assert over_budget.result == BLOCKED and over_budget.reasons
    assert over_budget.open_ids == (PACKAGES,)
    assert not over_budget.can_review
    assert over_budget.actions == {}


@pytest.mark.parametrize("index", range(4, 9))
def test_a_verified_approval_survives_restart_even_under_the_previous_allowance(index):
    rounds = [review(1, discovered=(PACKAGES,), remaining=(PACKAGES,))]
    for prior in range(2, index):
        rounds.append(review(prior, remaining=(PACKAGES,)))
    rounds.append(review(index, attempted=(PACKAGES,), closed=(PACKAGES,)))
    decision = replay(rounds)
    assert decision.result == PASSED
    assert not decision.can_review


def test_a_single_review_ends_with_findings_open():
    decision = replay([review(1, discovered=(PACKAGES,), remaining=(PACKAGES,))], mode="single")
    assert set(decision.open_ids) == {PACKAGES}
    assert not decision.can_review
    assert decision.result == FAILED


def test_a_pending_check_requires_resuming_the_current_round():
    current = review(1)
    current["checks"] = []
    current["verdict"] = PENDING
    decision = replay([current])
    assert decision.round == 1
    assert decision.result == PENDING
    assert set(decision.pending_checks) == set(assignment()["checks"])
    assert not decision.can_review
