import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scheduler_support import (
    LIFECYCLE, NO_GO, approval, assert_held, assert_hold, checkout_state, child_delivery,
    git, interrupt_checkpoint_write, launch_probe, race,
    reservations, task_ids, write_hidden_draft,
    delivery_fixture as delivery_fixture,
    headroom_launcher as headroom_launcher,
    interrupted_rebase_fixture as interrupted_rebase_fixture,
    pending_sibling_fixture as pending_sibling_fixture,
    scheduler_seed as scheduler_seed,
)


@pytest.mark.parametrize("change", ["integration", "task", "parent", "staged", "ownership", "interrupted"])
def test_invalidate_acceptance_and_repeat_checks_and_fresh_review_when_the_integration_base_changes(delivery, change):
    delivery.describe({1: [1], 2: [2]}, parents={2: [1]})
    delivery.publish(1)
    integration = delivery.start()["prs"]["PR-2"]["integration"]
    delivery.finish(2, pr="PR-2")
    candidate = delivery.prepare(2, pr="PR-2")
    path = Path(integration["path"])
    worker = delivery.workers[2]["path"]
    lock = Path(git(path, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
    if change == "integration":
        git(path, "commit", "--allow-empty", "-qm", "other integration")
    elif change == "task":
        git(worker, "commit", "--allow-empty", "-qm", "after review")
    elif change == "parent":
        git(delivery.repo, "update-ref", "refs/remotes/origin/feature-1", "main")
    elif change == "staged":
        (path / "foreign").write_bytes(b"owned by another contributor")
        git(path, "add", "foreign")
    elif change == "ownership":
        git(path, "switch", "-qc", "foreign")
    else:
        lock.touch()
    before = git(path, "rev-parse", "HEAD")
    assert_hold(delivery.coordinate("integrate", **approval(candidate)), "")
    assert git(path, "rev-parse", "HEAD") == before
    assert git(delivery.repo, "rev-parse", "feature-2") == before
    if change == "staged":
        assert git(path, "show", ":foreign") == "owned by another contributor"
    if change == "interrupted":
        lock.unlink()
        assert delivery.coordinate("status")["prs"]["PR-2"]["completed"] == []
    if change == "integration":
        assert_hold(delivery.coordinate("integrate", **approval(candidate)), "")
        reconciled = delivery.coordinate("resume", pr="PR-2", approved=True, tip=before, base_tip=integration["tip"])
        assert reconciled["status"] == "ok", reconciled
        revised = delivery.prepare(2, pr="PR-2")
        assert git(worker, "rev-parse", "HEAD^") == before
        assert revised["tip"] != candidate["tip"]
        stale = approval(candidate)
        for field in ("checks", "review"):
            assert_hold(delivery.coordinate("integrate", **{**approval(revised), field: stale[field]}), field)
        delivery.integrate(revised)
        assert git(path, "rev-parse", "HEAD") == revised["tip"]


def test_reject_a_batch_merge_across_pull_requests(delivery):
    delivery.start()
    delivery.finish(1)
    delivery.finish(2, pr="PR-2")
    candidate = delivery.prepare(1)
    other = delivery.prepare(2, pr="PR-2")
    assert_hold(delivery.coordinate("integrate", **approval(candidate), batch=[candidate, other]), "batch")
    switched = {**approval(candidate), "pr": "PR-2"}
    assert_hold(delivery.coordinate("integrate", **switched), "")
    for branch in ("feature-1", "feature-2"):
        assert git(delivery.repo, "rev-parse", branch) == delivery.request["tip"]


def test_keep_prior_work_and_both_reservations_when_siblings_conflict_during_rebase(delivery):
    delivery.describe({1: [1, 2]})
    integration = delivery.start()["prs"]["PR-1"]["integration"]
    second = Path(delivery.workers[2]["path"])
    (second / "feature-1.py").write_text("conflicting amount\n")
    git(second, "add", "feature-1.py")
    git(second, "commit", "-qm", "overlap with first worker")
    delivery.finish(2)
    original = git(second, "rev-parse", "HEAD")
    first = delivery.complete(1)
    before = reservations(delivery)
    assert_hold(delivery.coordinate("prepare", pr="PR-1", task=2), "conflict")
    assert git(integration["path"], "rev-parse", "HEAD") == first["tip"]
    assert git(second, "show", f"{original}:feature-1.py") == "conflicting amount"
    assert delivery.coordinate("status")["prs"]["PR-1"]["pending"] == [2]
    assert delivery.coordinate("dispatch").get("started") == []
    assert reservations(delivery) == before


@pytest.fixture(params=["ignored", "filtered"])
def finished_siblings(delivery, request):
    feature = "feature-1.py"
    repo = delivery.repo
    if request.param == "filtered":
        git(repo, "config", "filter.local.clean", "sed 's/^amount = 9$/amount = 0/'")
        (repo / ".gitattributes").write_text(f"{feature} filter=local\n")
        (repo / feature).write_text("amount = 0\n")
        git(repo, "add", ".gitattributes", feature)
        git(repo, "commit", "-qm", "track initial amount")
        git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        delivery.request["tip"] = git(repo, "rev-parse", "HEAD")
    delivery.describe({1: [1, 2]})
    integration = delivery.start()["prs"]["PR-1"]["integration"]
    assert delivery.finish(2)["status"] == "ok"
    assert delivery.finish(1)["status"] == "ok"
    candidate = delivery.prepare(1)
    if request.param == "ignored":
        with (repo / ".git/info/exclude").open("a") as exclude:
            exclude.write(f"\n{feature}\n")
    return Path(integration["path"]), candidate


def test_hold_fast_forward_before_it_overwrites_a_local_draft_hidden_from_git_status(delivery, finished_siblings):
    integration, candidate = finished_siblings
    draft = write_hidden_draft(integration)
    original = draft.read_bytes()
    refs = git(integration, "show-ref", "--head")

    reply = delivery.coordinate("integrate", **approval(candidate))

    assert_hold(reply, "")
    assert draft.read_bytes() == original
    assert git(integration, "show-ref", "--head") == refs
    state = delivery.coordinate("status")["prs"]["PR-1"]
    assert state["completed"] == []
    assert state["pending"] == [2, 1]


def test_hold_sibling_rebase_before_it_overwrites_a_local_draft_hidden_from_git_status(delivery, finished_siblings):
    integration, candidate = finished_siblings
    delivery.integrate(candidate)
    sibling = Path(delivery.workers[2]["path"])
    assert git(sibling, "rev-parse", "HEAD^") != candidate["tip"]
    draft = write_hidden_draft(sibling)
    original = draft.read_bytes()
    refs = git(sibling, "show-ref", "--head")

    reply = delivery.coordinate("prepare", pr="PR-1", task=2)

    assert_hold(reply, "")
    assert draft.read_bytes() == original
    assert git(sibling, "show-ref", "--head") == refs
    assert git(integration, "rev-parse", "HEAD") == candidate["tip"]
    state = delivery.coordinate("status")["prs"]["PR-1"]
    assert state["completed"] == [1]
    assert state["pending"] == [2]


@pytest.mark.parametrize("reviewer", ["owner-1", "  ", None], ids=["owner", "blank", "missing"])
def test_hold_fast_forward_without_a_named_independent_reviewer(delivery, reviewer):
    delivery.describe({1: [1]})
    path = delivery.start()["prs"]["PR-1"]["integration"]["path"]
    delivery.finish(1)
    candidate = delivery.prepare(1)
    event = approval(candidate)
    if reviewer is None:
        del event["review"]["reviewer"]
    else:
        event["review"]["reviewer"] = reviewer

    assert_hold(delivery.coordinate("integrate", **event), "")
    assert git(path, "rev-parse", "HEAD") == candidate["base_tip"]
    assert delivery.coordinate("status")["prs"]["PR-1"]["completed"] == []


def test_allow_named_independent_review_and_keep_unrelated_ignored_outputs_through_fast_forward_and_sibling_rebase(delivery):
    delivery.describe({1: [1, 2]})
    integration = Path(delivery.start()["prs"]["PR-1"]["integration"]["path"])
    sibling = Path(delivery.workers[2]["path"])
    delivery.finish(2)
    delivery.finish(1)
    candidate = delivery.prepare(1)
    with (delivery.repo / ".git/info/exclude").open("a") as exclude:
        exclude.write("\nbuild.log\n")
    for path in (integration, sibling):
        (path / "build.log").write_bytes(b"local output")
        assert git(path, "check-ignore", "build.log") == "build.log"
    event = approval(candidate)
    event["review"]["reviewer"] = "Ana"

    reply = delivery.coordinate("integrate", **event)
    assert reply["status"] == "ok", reply
    assert git(integration, "rev-parse", "HEAD") == candidate["tip"]
    assert (integration / "build.log").read_bytes() == b"local output"
    prepared = delivery.prepare(2)
    assert git(sibling, "rev-parse", "HEAD^") == candidate["tip"]
    assert git(sibling, "rev-parse", "HEAD") == prepared["tip"]
    assert (sibling / "build.log").read_bytes() == b"local output"


def publication(candidate, *, base="main", branch="feature-1"):
    return {**approval(candidate), "base": base, "branch": branch}


def request_handoff(delivery, proposal):
    reply = delivery.coordinate("publish", **proposal)
    assert reply.get("handoff"), reply
    return reply["handoff"]


def confirm_draft(delivery, handoff):
    git(delivery.repo, "update-ref", f"refs/remotes/origin/{handoff['branch']}", handoff["tip"])
    observed = {**handoff, "draft": 57, "verified": True}
    reply = delivery.coordinate("confirm", **observed)
    assert reply["status"] == "ok", reply
    assert reply["prs"][handoff["pr"]]["draft"] == 57
    return observed


def test_serialize_branch_and_draft_updates_when_workers_finish_together(delivery):
    delivery.describe({1: [1, 2]}, needs={2: [1]})
    delivery.start()
    delivery.complete(1)
    child, = delivery.coordinate("dispatch")["started"]
    assert git(child["path"], "show", "HEAD:feature-1.py") == "amount = 1"
    delivery.workers[2] = child
    delivery.finish(2)
    candidate = delivery.prepare(2)

    def integrate():
        return delivery.coordinate("integrate", **approval(candidate))

    results = race(integrate, integrate)
    assert any(reply["status"] == "ok" for reply in results)
    assert git(delivery.repo, "rev-parse", "feature-1") == candidate["tip"]
    assert git(delivery.repo, "rev-list", "--count", "main..feature-1") == "2"

    def publish():
        return delivery.coordinate("publish", **publication(candidate))

    replies = race(publish, publish)
    handoffs = [reply["handoff"] for reply in replies if reply.get("handoff")]
    assert len(handoffs) == 1, replies
    handoff = handoffs[0]
    assert (handoff["branch"], handoff["base"], handoff["tip"]) == ("feature-1", "main", candidate["tip"])
    observed = confirm_draft(delivery, handoff)
    assert delivery.coordinate("confirm", **observed)["prs"]["PR-1"]["draft"] == 57
    assert not publish().get("handoff")


def test_wait_for_every_pull_request_task_before_handing_off_the_reviewed_tip(delivery):
    delivery.describe({1: [1, 2]})
    delivery.start()
    first = delivery.complete(1)
    assert_hold(delivery.coordinate("publish", **publication(first)), "task")
    final = delivery.complete(2)
    assert request_handoff(delivery, publication(final))["tip"] == final["tip"]


@pytest.mark.parametrize("change", [
    "missing", "stale", "failed", "author", "checks", "approval",
    "destination", "base", "tip", "unauthorized", "excluded",
])
def test_withhold_publication_when_the_required_independent_review_is_missing_or_stale(delivery, change):
    delivery.describe({1: [1]})
    delivery.start()
    candidate = delivery.complete(1)
    inputs = publication(candidate)
    if change == "missing":
        inputs.pop("review")
    elif change == "stale":
        inputs["review"]["tip"] = delivery.request["tip"]
    elif change == "failed":
        inputs["review"]["verdict"] = "FAIL"
    elif change == "author":
        inputs["review"]["reviewer"] = "owner-1"
    elif change == "checks":
        inputs["checks"] = delivery.request["tip"]
    elif change == "approval":
        inputs["approved"] = False
    elif change == "destination":
        inputs["branch"] = "foreign"
    elif change == "base":
        inputs["base"] = "foreign"
    elif change == "tip":
        inputs["tip"] = delivery.request["tip"]
    elif change == "unauthorized":
        delivery.request["authorized"] = False
    else:
        delivery.request["eligible"] = {"PR-1": []}
    refused = delivery.coordinate("publish", **inputs)
    assert_hold(refused, "")
    assert refused["reason"]
    assert delivery.coordinate("status")["prs"]["PR-1"].get("publication") is None
    assert git(delivery.repo, "rev-parse", "feature-1") == candidate["tip"]
    assert git(delivery.repo, "branch", "-r", "--list", "origin/feature-1") == ""
    delivery.request["authorized"] = True
    delivery.request["eligible"] = {"PR-1": [1]}
    assert request_handoff(delivery, publication(candidate))["tip"] == candidate["tip"]


def test_resume_a_matching_branch_without_repeating_a_merge_or_opening_a_second_draft(delivery):
    branch = child_delivery(delivery)
    delivery.complete(3, pr="PR-3")
    candidate = delivery.complete(4, pr="PR-3")
    proposal = publication(candidate, base="feature-2", branch="feature-3")
    handoff = request_handoff(delivery, proposal)
    assert handoff["base"] == "feature-2"
    observed = confirm_draft(delivery, handoff)
    before = git(delivery.repo, "reflog", "show", "feature-3")
    slots = reservations(delivery)
    for _ in range(2):
        resumed = delivery.coordinate("resume", **observed)
        assert resumed["status"] == "ok", resumed
        assert resumed["prs"]["PR-3"]["draft"] == 57
        assert not resumed.get("handoff")
        assert not resumed.get("started")
        assert not delivery.coordinate("publish", **proposal).get("handoff")
    assert git(delivery.repo, "reflog", "show", "feature-3") == before
    assert git(branch["path"], "rev-parse", "HEAD") == candidate["tip"]
    assert reservations(delivery) == slots


@pytest.mark.parametrize("change", ["base", "parent", "destination", "authorization"])
def test_refuse_to_resume_when_the_recorded_base_differs_from_the_verified_base(delivery, change):
    integration = child_delivery(delivery)
    before = reservations(delivery)
    if change == "base":
        delivery.parents[3] = [1, 2]
        delivery.write_plan()
    elif change == "parent":
        git(delivery.repo, "update-ref", "refs/remotes/origin/feature-1", "main")
    elif change == "destination":
        delivery.request["prs"]["PR-3"]["branch"] = "foreign"
    else:
        delivery.request["eligible"]["PR-3"] = [4]
    refused = delivery.coordinate(
        "resume", pr="PR-3", approved=True, base_tip=integration["tip"], tip=integration["tip"],
    )
    assert_hold(refused, "")
    assert refused["reason"]
    assert git(integration["path"], "rev-parse", "HEAD") == integration["tip"]
    assert reservations(delivery) == before


@pytest.mark.parametrize("outcome", ["created", "absent"])
def test_reconcile_an_interrupted_publication_before_retrying_it(delivery, outcome):
    delivery.describe({1: [1]})
    delivery.start()
    candidate = delivery.complete(1)
    proposal = publication(candidate)
    handoff = request_handoff(delivery, proposal)
    assert handoff["tip"] == candidate["tip"]
    assert git(delivery.repo, "branch", "-r", "--list", "origin/feature-1") == ""
    assert_hold(delivery.coordinate("publish", **proposal), "reconcil")
    assert_hold(delivery.coordinate("resume", pr="PR-1"), "reconcil")
    assert_hold(delivery.coordinate("confirm", **handoff, draft=57, verified=True), "tip")
    if outcome == "created":
        confirm_draft(delivery, handoff)
        assert not delivery.coordinate("publish", **proposal).get("handoff")
    else:
        observed = delivery.coordinate("confirm", **handoff, draft=None, verified=True)
        assert observed["status"] == "ok", observed
        assert not observed.get("handoff")
        retry = delivery.coordinate("publish", **proposal)
        assert retry["handoff"]["tip"] == candidate["tip"]


@pytest.mark.parametrize("change", ["base", "branch", "tip", "draft", "verified", "remote", "authorization"])
def test_confirm_only_the_observed_draft_at_the_authorized_destination_and_tip(delivery, change):
    delivery.describe({1: [1]})
    delivery.start()
    candidate = delivery.complete(1)
    handoff = request_handoff(delivery, publication(candidate))
    observed = {**handoff, "draft": 57, "verified": True}
    remote = "refs/remotes/origin/feature-1"
    git(delivery.repo, "update-ref", remote, candidate["tip"])
    if change == "remote":
        git(delivery.repo, "update-ref", remote, "main")
    elif change == "authorization":
        delivery.request["authorized"] = False
    else:
        observed[change] = {
            "base": "foreign", "branch": "foreign", "tip": delivery.request["tip"],
            "draft": None, "verified": False,
        }[change]
    refused = delivery.coordinate("confirm", **observed)
    assert_hold(refused, "")
    assert refused["reason"]
    assert delivery.coordinate("status")["prs"]["PR-1"].get("draft") is None
    delivery.request["authorized"] = True
    confirm_draft(delivery, handoff)


@pytest.mark.parametrize("change", ["branch", "tip", "remote", "authorization", "parent", "base", "draft"])
def test_recheck_a_confirmed_draft_before_reusing_its_branch_on_resume(delivery, change):
    delivery.describe({1: [1], 2: [2]}, parents={2: [1]})
    delivery.publish(1)
    integration = delivery.start()["prs"]["PR-2"]["integration"]
    candidate = delivery.complete(2, pr="PR-2")
    proposal = publication(candidate, base="feature-1", branch="feature-2")
    observed = confirm_draft(delivery, request_handoff(delivery, proposal))
    if change == "tip":
        git(integration["path"], "commit", "--allow-empty", "-qm", "unreviewed")
    elif change == "remote":
        git(delivery.repo, "update-ref", "refs/remotes/origin/feature-2", "main")
    elif change == "authorization":
        delivery.request["authorized"] = False
    elif change == "parent":
        git(delivery.repo, "update-ref", "refs/remotes/origin/feature-1", "main")
    else:
        observed[change] = {"branch": "foreign", "base": "main", "draft": 58}[change]
    before = git(delivery.repo, "show-ref")
    refused = delivery.coordinate("resume", **observed)
    assert_hold(refused, "")
    assert refused["reason"]
    assert git(delivery.repo, "show-ref") == before
    assert delivery.coordinate("status")["prs"]["PR-2"]["draft"] == 57


def stopped_commit(delivery, worker):
    path = Path(worker["path"])
    feature = f"feature-{worker['task']}.py"
    (path / feature).write_text("amount = 40\n")
    git(path, "add", feature)
    git(path, "commit", "-qm", "Record work before stopping")
    record = delivery.coordinate("status")["prs"][worker["pr"]]
    return {
        "pr": worker["pr"], "task": worker["task"], "attempt": worker["attempt"],
        "previous_tip": worker["tip"], "tip": git(path, "rev-parse", "HEAD"),
        "base_tip": record["integration"]["tip"], "verified": True, "approved": True, "stopped": True,
    }


def assert_rejected_stop(delivery, event):
    before = delivery.coordinate("status")["prs"]
    checkouts = checkout_state(delivery)
    assert_hold(delivery.coordinate("reconcile_stopped", **event), "")
    assert delivery.coordinate("status")["prs"] == before
    assert checkout_state(delivery) == checkouts


def assert_fresh_restart(delivery, event):
    worker, = delivery.coordinate("dispatch")["started"]
    previous = delivery.workers[event["task"]]
    assert worker == {**previous, "attempt": previous["attempt"] + 1, "tip": event["tip"]}
    assert git(worker["path"], "rev-parse", "HEAD") == event["tip"]
    delivery.request["active"] = [worker]
    assert launch_probe(delivery, worker["task"]) == ("finished", True)
    delivery.request["active"] = []
    delivery.workers[worker["task"]] = worker
    return worker


@pytest.mark.parametrize("hold", ["local failure", "global pause"])
def test_restart_unfinished_commits_in_place_only_after_reconciliation_and_explicit_recovery(*, delivery, hold):
    delivery.describe({1: [1]})
    worker, = delivery.start()["started"]
    event = stopped_commit(delivery, worker)
    if hold == "global pause":
        assert_hold(delivery.coordinate("pause", pr="PR-1"), "paus")
        assert delivery.coordinate("account", pr="PR-1", task=1, stopped=True)["status"] == "ok"
        recover = {"action": "resume", "pr": "PR-1"}
    else:
        assert_hold(delivery.coordinate("fail", pr="PR-1", task=1, scope="local"), "")
        recover = {"action": "retry", "pr": "PR-1", "task": 1}
    assert_hold(delivery.coordinate(**recover), "")
    before = delivery.coordinate("status")["prs"]["PR-1"]
    slots = reservations(delivery)
    reply = delivery.coordinate("reconcile_stopped", **event)
    assert reply["status"] == "ok", reply
    assert task_ids(reply) == []
    assert reply["prs"]["PR-1"] == {**before, "workers": {"1": {**worker, "tip": event["tip"]}}}
    assert task_ids(delivery.coordinate("dispatch")) == []
    assert_hold(delivery.coordinate("prepare", pr="PR-1", task=1), "")
    assert_rejected_stop(delivery, event)
    assert delivery.coordinate(**recover)["status"] == "ok"
    restarted = assert_fresh_restart(delivery, event)
    assert reservations(delivery) == slots
    assert_hold(delivery.coordinate("finish", pr="PR-1", task=1, tip=event["tip"], attempt=worker["attempt"]), "")
    assert delivery.coordinate("finish", pr="PR-1", task=1, tip=event["tip"], attempt=restarted["attempt"])["status"] == "ok"
    candidate = delivery.prepare(1)
    assert candidate["tip"] == event["tip"]
    assert_hold(delivery.coordinate("integrate", **{**approval(candidate), "checks": worker["tip"]}), "")
    stale = approval({**candidate, "tip": worker["tip"]})["review"]
    assert_hold(delivery.coordinate("integrate", **{**approval(candidate), "review": stale}), "")
    assert delivery.integrate(candidate)["prs"]["PR-1"]["completed"] == [1]


def test_recover_a_stopped_sibling_from_its_own_base_after_another_task_advances_integration(delivery):
    delivery.describe({1: [1, 2]})
    first, second = delivery.start()["started"]
    accepted = delivery.complete(first["task"])
    delivery.done.append(1)
    delivery.write_plan()
    event = stopped_commit(delivery, second)
    assert event["base_tip"] == accepted["tip"] != event["previous_tip"]
    assert git(second["path"], "rev-parse", "HEAD^") == event["previous_tip"]
    assert_hold(delivery.coordinate("fail", pr="PR-1", task=2, scope="local"), "")
    before = delivery.coordinate("status")["prs"]["PR-1"]
    result = delivery.coordinate("reconcile_stopped", **event)
    assert result["status"] == "ok", result
    workers = {**before["workers"], "2": {**second, "tip": event["tip"]}}
    assert result["prs"]["PR-1"] == {**before, "workers": workers}
    assert delivery.coordinate("retry", pr="PR-1", task=2)["status"] == "ok"
    assert_fresh_restart(delivery, event)
    assert delivery.coordinate("finish", pr="PR-1", task=2, attempt=2, tip=event["tip"])["status"] == "ok"
    candidate = delivery.prepare(2)
    assert candidate["base_tip"] == accepted["tip"]
    assert candidate["tip"] != event["tip"]
    assert delivery.integrate(candidate)["prs"]["PR-1"]["completed"] == [1, 2]


@pytest.fixture
def failed_worker(delivery):
    delivery.describe({1: [1]})
    worker, = delivery.start()["started"]
    event = stopped_commit(delivery, worker)
    failure = delivery.coordinate("fail", pr="PR-1", task=1, scope="local")
    assert failure["prs"]["PR-1"]["failed"] == 1
    return event


@pytest.mark.parametrize("changes", [
    {"attempt": 2}, {"attempt": True}, {"verified": False}, {"approved": False}, {"stopped": False},
    {"previous_tip": "0" * 40}, {"tip": "0" * 40}, {"base_tip": "0" * 40}, {"task": 2}, {"pr": "PR-2"},
])
def test_preserve_the_failed_assignment_when_the_stop_receipt_is_stale_or_incomplete(*, delivery, failed_worker, changes):
    assert_rejected_stop(delivery, {**failed_worker, **changes})


@pytest.mark.parametrize("change", [
    "authorization", "eligibility", "scope", "owner", "branch", "dirty", "unfinished Git operation",
    "unchanged", "moved integration", "lost reservation", "missing attempt",
])
def test_require_the_same_authorized_clean_checkout_and_a_verified_advance_after_failure(*, delivery, failed_worker, change):
    worker = delivery.workers[1]
    path = Path(worker["path"])
    if change == "authorization":
        delivery.request["authorized"] = False
    elif change == "eligibility":
        delivery.request["eligible"] = {}
    elif change == "scope":
        delivery.request["tasks"]["1"]["writes"] = ["other.py"]
    elif change == "owner":
        delivery.request["prs"]["PR-1"]["owner"] = "replacement"
    elif change == "branch":
        git(path, "switch", "-qc", "foreign")
    elif change == "dirty":
        (path / "feature-1.py").write_text("amount = 43\n")
        git(path, "add", "feature-1.py")
    elif change == "unfinished Git operation":
        Path(git(path, "rev-parse", "--path-format=absolute", "--git-path", "rebase-merge")).mkdir()
    elif change == "unchanged":
        git(path, "reset", "--keep", worker["tip"])
        failed_worker["tip"] = worker["tip"]
    elif change == "moved integration":
        integration = delivery.coordinate("status")["prs"]["PR-1"]["integration"]
        git(integration["path"], "commit", "--allow-empty", "-qm", "Unrecorded change")
    elif change == "lost reservation":
        (delivery.repo / ".git/worktree-capacity.json").write_text("[]")
    elif change == "missing attempt":
        del failed_worker["attempt"]
    assert_rejected_stop(delivery, failed_worker)
    if change == "dirty":
        assert git(path, "show", ":feature-1.py") == "amount = 43"


def test_reject_a_verified_advance_when_a_parent_branch_has_moved(delivery):
    child_delivery(delivery)
    event = stopped_commit(delivery, delivery.workers[3])
    assert_hold(delivery.coordinate("fail", pr="PR-3", task=3, scope="local"), "")
    assert delivery.coordinate("account", pr="PR-3", task=4, stopped=True)["status"] == "ok"
    git(delivery.repo, "update-ref", "refs/remotes/origin/feature-2", "main")
    assert_rejected_stop(delivery, event)


def test_reject_a_replacement_commit_that_discards_the_previously_recovered_worker_commit(*, delivery, failed_worker):
    assert delivery.coordinate("reconcile_stopped", **failed_worker)["status"] == "ok"
    assert delivery.coordinate("retry", pr="PR-1", task=1)["status"] == "ok"
    worker = assert_fresh_restart(delivery, failed_worker)
    git(worker["path"], "reset", "--keep", failed_worker["previous_tip"])
    git(worker["path"], "commit", "--allow-empty", "-qm", "Different history")
    event = {**failed_worker, "attempt": 2, "previous_tip": worker["tip"], "tip": git(worker["path"], "rev-parse", "HEAD")}
    assert_hold(delivery.coordinate("fail", pr="PR-1", task=1, scope="local", attempt=2), "")
    assert_rejected_stop(delivery, event)


@pytest.mark.parametrize("state", ["running", "pending", "completed"])
def test_a_pause_cannot_convert_a_running_reported_or_accepted_task_into_unfinished_work(*, delivery, state):
    delivery.describe({1: [1]})
    assert task_ids(delivery.start()) == [1]
    if state == "pending":
        assert delivery.finish(1)["status"] == "ok"
    elif state == "completed":
        delivery.complete(1)
    saved = delivery.coordinate("status")["prs"]["PR-1"]["workers"]["1"]
    event = stopped_commit(delivery, saved)
    assert_hold(delivery.coordinate("pause", pr="PR-1"), "paus")
    assert_rejected_stop(delivery, event)
    assert_hold(delivery.coordinate("dispatch"), "paus")


def test_recover_an_interrupted_pending_rebase_during_pause_and_require_new_review(*, delivery, interrupted_rebase, pending_sibling):
    assert_hold(delivery.coordinate("pause", pr="PR-1"), "paus")
    assert_hold(delivery.coordinate("resume", pr="PR-1"), "")
    worker = pending_sibling["workers"]["2"]
    event = {**interrupted_rebase, "attempt": worker["attempt"], "stopped": True}
    assert_rejected_stop(delivery, {**event, "approved": False})
    assert_rejected_stop(delivery, {**event, "base_tip": worker["tip"]})
    reply = delivery.coordinate("reconcile_stopped", **event)
    assert reply["status"] == "ok", reply
    updated = {**pending_sibling["workers"], "2": {**worker, "tip": event["tip"]}}
    assert reply["prs"]["PR-1"] == {**pending_sibling, "workers": updated}
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert_hold(delivery.coordinate("prepare", pr="PR-1", task=2), "paus")
    assert delivery.coordinate("resume", pr="PR-1")["status"] == "ok"
    candidate = {key: event[key] for key in ("pr", "task", "base_tip", "tip")}
    assert_hold(delivery.coordinate("integrate", **approval(candidate)), "")
    assert delivery.prepare(2) == candidate
    assert delivery.integrate(candidate)["prs"]["PR-1"]["completed"] == [1, 2]


def test_account_for_every_worker_on_a_failed_pull_request_before_retrying(delivery):
    delivery.describe({1: [1, 2, 3], 2: [4], 3: [5]}, parents={2: [1]})
    delivery.request["clients"] = 3
    assert task_ids(delivery.start()) == [1, 2, 3]
    assert delivery.finish(1)["status"] == "ok"
    before = reservations(delivery)
    failure = delivery.coordinate("fail", scope="local", pr="PR-1", task=2)
    assert_hold(failure, "")
    assert failure["reason"]
    assert reservations(delivery) == before
    assert_hold(delivery.coordinate("retry", pr="PR-1", task=2), "worker")
    assert task_ids(delivery.coordinate("dispatch")) == [5]
    assert_hold(delivery.coordinate("retry", pr="PR-1", task=2), "worker")
    accounted = delivery.coordinate("account", pr="PR-1", task=3, stopped=True)
    assert accounted["status"] == "ok", accounted
    state = delivery.coordinate("retry", pr="PR-1", task=2)
    assert state["status"] == "ok", state
    assert state["prs"]["PR-1"]["pending"] == [1]
    restarted = delivery.coordinate("dispatch")
    assert task_ids(restarted) == [2, 3]
    assert restarted["prs"]["PR-1"]["pending"] == [1]
    for worker in restarted["started"]:
        assert worker["path"] == delivery.workers[worker["task"]]["path"]
    assert delivery.coordinate("status")["prs"]["PR-3"]["active"] == [5]
    for worker in restarted["started"]:
        assert worker.get("attempt") == 2
        assert worker == restarted["prs"]["PR-1"]["workers"][str(worker["task"])]


@pytest.mark.parametrize("scope", ["shared", "unknown"])
def test_stop_all_assignments_when_a_failure_threatens_shared_state_or_has_unknown_scope(delivery, scope):
    delivery.request["clients"] = 1
    delivery.start()
    reply = delivery.coordinate("fail", pr="PR-1", task=1, scope=scope)
    assert reply["status"] == "held"
    delivery.request["clients"] = 2
    assert_hold(delivery.coordinate("dispatch"), scope)
    assert git(delivery.repo, "branch", "--list", "feature-2") == ""


@pytest.fixture
def first_checkout_collision(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={2: [1]})
    delivery.publish(1)
    git(delivery.repo, "branch", "tasks/payments/PR-2-task-2")
    reply = delivery.start({"PR-2": [2]})
    assert_held(reply, 2, "branch")
    record = reply["prs"]["PR-2"]
    assert record["workers"] == {}
    assert_hold(delivery.coordinate("pause", pr="PR-2"), "paus")
    return record


def test_resume_unrelated_work_after_a_first_checkout_collision_and_retry_on_the_prepared_base(*, delivery, first_checkout_collision):
    before = first_checkout_collision
    delivery.request["eligible"]["PR-3"] = [3]
    assert_hold(delivery.coordinate("dispatch"), "paus")
    reply = delivery.coordinate("resume", pr="PR-2")
    assert reply["status"] == "ok", reply
    assert reply["prs"]["PR-2"] == before
    retry = delivery.coordinate("dispatch")
    assert task_ids(retry) == [3]
    assert_held(retry, 2, "branch")
    assert retry["prs"]["PR-2"] == before
    git(delivery.repo, "branch", "-m", "tasks/payments/PR-2-task-2", "saved-work")
    started = delivery.coordinate("dispatch")
    assert task_ids(started) == [2]
    assert started["prs"]["PR-2"]["integration"] == before["integration"]
    assert started["started"][0]["tip"] == before["integration"]["tip"]
    assert started["started"][0]["attempt"] == 1
    assert task_ids(delivery.coordinate("dispatch")) == []


@pytest.mark.parametrize("change", [
    "owner", "branch", "parent", "root", "advanced checkout", "dirty checkout", "missing authorization",
    "missing assignment", "another PR's task", "completed", "pending", "candidate", "accepted", "gate_fix",
])
def test_keep_the_run_paused_after_a_first_checkout_collision_when_ownership_base_or_assignment_is_uncertain(
    *, delivery, first_checkout_collision, change,
):
    request = delivery.request
    record = first_checkout_collision
    path = Path(record["integration"]["path"])
    if change == "owner":
        request["prs"]["PR-2"]["owner"] = "another-owner"
    elif change == "branch":
        request["prs"]["PR-2"]["branch"] = "another-branch"
    elif change == "parent":
        git(delivery.repo, "update-ref", "refs/remotes/origin/feature-1", "main")
    elif change == "root":
        request["tip"] = record["integration"]["tip"]
    elif change == "advanced checkout":
        git(path, "commit", "--allow-empty", "-qm", "outside update")
    elif change == "dirty checkout":
        (path / "outside").write_bytes(b"local draft")
    elif change == "missing authorization":
        request["authorized"] = False
    elif change == "missing assignment":
        request["eligible"] = {"PR-3": [3]}
    elif change == "another PR's task":
        request["eligible"]["PR-2"] = [3]
    else:
        candidate = dict(pr="PR-2", task=2, tip=record["integration"]["tip"], base_tip=request["tip"])
        record[change] = [2] if change in ("completed", "pending") else candidate
        (delivery.repo / ".git/delivery-payments/PR-2.json").write_text(json.dumps(record))
    before = checkout_state(delivery)
    assert_hold(delivery.coordinate("resume", pr="PR-2"), "")
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert delivery.coordinate("status")["prs"]["PR-2"] == record
    assert checkout_state(delivery) == before


def pause_after_fast_forward(*, delivery, groups):
    delivery.describe({1: [1], **groups}, parents={2: [1]})
    delivery.publish(1)
    assert task_ids(delivery.start()) == [task for tasks in groups.values() for task in tasks]
    assert delivery.finish(3, pr="PR-2")["status"] == "ok"
    assert delivery.finish(2, pr="PR-2")["status"] == "ok"
    candidate = delivery.prepare(2, pr="PR-2")
    saved = delivery.coordinate("status")["prs"]["PR-2"]
    path = saved["integration"]["path"]
    assert git(path, "rev-parse", "HEAD") == candidate["base_tip"]
    interrupt_checkpoint_write(delivery=delivery, action=lambda: delivery.coordinate("integrate", **approval(candidate)))
    assert git(path, "rev-parse", "HEAD") == candidate["tip"]
    assert delivery.coordinate("status")["prs"]["PR-2"] == saved
    assert_hold(delivery.coordinate("pause", pr="PR-2"), "paus")
    return {**approval(candidate), "attempt": saved["workers"]["2"]["attempt"], "verified": True}


@pytest.fixture
def interrupted_fast_forward(delivery):
    return pause_after_fast_forward(delivery=delivery, groups={2: [2, 3]})


def reconcile_after_every_writer_stops(*, delivery, event, sibling):
    account = dict(pr=sibling["pr"], task=sibling["task"], attempt=sibling["attempt"])
    assert_hold(delivery.coordinate("account", **account, stopped=False), "")
    assert_hold(delivery.coordinate("reconcile_integration", **event), "")
    accounted = delivery.coordinate("account", **account, stopped=True)
    assert accounted["status"] == "ok", accounted
    saved = accounted["prs"]
    before = checkout_state(delivery)
    delivery.request["active"] = [delivery.workers[4]]
    assert_hold(delivery.coordinate("reconcile_integration", **event), "")
    delivery.request["active"] = []
    assert_hold(delivery.coordinate("reconcile_integration", **{**event, "approved": False}), "")
    scope = delivery.request["tasks"]["4"]
    delivery.request["tasks"]["4"] = {**scope, "writes": ["different.py"]}
    assert_hold(delivery.coordinate("reconcile_integration", **event), "")
    delivery.request["tasks"]["4"] = scope
    assert delivery.coordinate("status")["prs"] == saved
    result = delivery.coordinate("reconcile_integration", **event)
    assert result["status"] == "ok", result.get("reason")
    record = saved["PR-2"]
    integration = {**record["integration"], "tip": event["tip"]}
    updated = {**record, "integration": integration, "candidate": None}
    assert result["prs"] == {**saved, "PR-2": updated}
    assert checkout_state(delivery) == before
    assert_hold(delivery.coordinate("reconcile_integration", **event), "")
    assert_hold(delivery.coordinate("resume", pr="PR-2"), "")
    assert_hold(delivery.coordinate("dispatch"), "paus")
    return result["prs"]


@pytest.mark.parametrize("sibling_pr", ["PR-2", "PR-3"], ids=["same PR", "another PR"])
def test_reconcile_an_interrupted_fast_forward_separately_from_committed_work_on_a_stopped_task(*, delivery, sibling_pr):
    groups = {2: [2, 3, 4]} if sibling_pr == "PR-2" else {2: [2, 3], 3: [4]}
    event = pause_after_fast_forward(delivery=delivery, groups=groups)
    worker = delivery.workers[4]
    sibling = stopped_commit(delivery, worker)
    records = reconcile_after_every_writer_stops(delivery=delivery, event=event, sibling=sibling)
    record = records[sibling_pr]
    stopped = {**sibling, "base_tip": record["integration"]["tip"]}
    assert_rejected_stop(delivery, {**stopped, "verified": False})
    recovered = delivery.coordinate("reconcile_stopped", **stopped)
    assert recovered["status"] == "ok", recovered
    workers = {**record["workers"], "4": {**worker, "tip": sibling["tip"]}}
    assert recovered["prs"] == {**records, sibling_pr: {**record, "workers": workers}}
    assert_rejected_stop(delivery, stopped)
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert delivery.coordinate("resume", pr="PR-2")["status"] == "ok"
    revised = dict(pr="PR-2", task=2, base_tip=event["tip"], tip=event["tip"])
    assert_hold(delivery.coordinate("integrate", **approval(revised)), "")
    assert delivery.prepare(2, pr="PR-2") == revised
    assert_hold(delivery.coordinate("integrate", **{**approval(revised), "checks": event["base_tip"]}), "")
    failed_review = {**event["review"], "verdict": "BLOCK"}
    assert_hold(delivery.coordinate("integrate", **{**approval(revised), "review": failed_review}), "")
    accepted = delivery.integrate(revised)["prs"]["PR-2"]
    assert accepted["completed"] == [2] and accepted["pending"] == [3]
    assert_hold(delivery.coordinate("integrate", **approval(revised)), "")
    assert git(accepted["integration"]["path"], "rev-list", "--count", event["base_tip"] + "..HEAD") == "1"
    assert_fresh_restart(delivery, stopped)
    assert task_ids(delivery.coordinate("dispatch")) == []


def test_recover_an_interrupted_fast_forward_once_while_paused_then_require_preparation_checks_and_independent_review(
    *, delivery, interrupted_fast_forward,
):
    event = interrupted_fast_forward
    saved = delivery.coordinate("status")["prs"]["PR-2"]
    before = checkout_state(delivery)
    assert_hold(delivery.coordinate("resume", pr="PR-2"), "")
    (delivery.home / "interrupted").unlink()
    interrupt_checkpoint_write(delivery=delivery, action=lambda: delivery.coordinate("reconcile_integration", **event))
    assert delivery.coordinate("status")["prs"]["PR-2"] == saved
    recovered = delivery.coordinate("reconcile_integration", **event)
    assert recovered["status"] == "ok", recovered
    integration = {**saved["integration"], "tip": event["tip"]}
    assert recovered["prs"]["PR-2"] == {**saved, "integration": integration, "candidate": None}
    assert checkout_state(delivery) == before
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert_hold(delivery.coordinate("prepare", pr="PR-2", task=2), "paus")
    assert delivery.coordinate("resume", pr="PR-2")["status"] == "ok"
    assert_hold(delivery.coordinate("integrate", **approval(saved["candidate"])), "")
    assert_hold(delivery.coordinate("prepare", pr="PR-2", task=3), "order")
    revised = delivery.prepare(2, pr="PR-2")
    assert revised == {**saved["candidate"], "base_tip": event["tip"]}
    assert_hold(delivery.coordinate("integrate", **approval(saved["candidate"])), "")
    failed_review = {**event["review"], "verdict": "BLOCK"}
    assert_hold(delivery.coordinate("integrate", **{**approval(revised), "checks": event["base_tip"]}), "")
    assert_hold(delivery.coordinate("integrate", **{**approval(revised), "review": failed_review}), "")
    result = delivery.integrate(revised)["prs"]["PR-2"]
    assert result["completed"] == [2]
    assert result["pending"] == [3]
    assert result["accepted"] == revised
    assert_hold(delivery.coordinate("integrate", **approval(revised)), "")
    assert checkout_state(delivery) == before
    assert delivery.prepare(3, pr="PR-2")["base_tip"] == event["tip"]


@pytest.mark.parametrize("change", [
    {"approved": False}, {"verified": False}, {"task": 3}, {"attempt": 2}, {"pr": "PR-1"},
    {"base_tip": "wrong"}, {"tip": "wrong"}, {"checks": "wrong"},
    {"review": {"reviewer": "owner-2"}}, {"review": {"verdict": "BLOCK"}}, {"review": {"tip": "wrong"}},
], ids=["approval", "verification", "sibling", "attempt", "other PR", "base", "tip", "checks", "owner", "verdict", "review tip"])
def test_keep_an_interrupted_fast_forward_paused_without_exact_authorization_for_the_prepared_task(
    *, delivery, interrupted_fast_forward, change,
):
    event = {**interrupted_fast_forward, **change}
    if "review" in change:
        event["review"] = {**interrupted_fast_forward["review"], **change["review"]}
    before = delivery.coordinate("status")["prs"]
    assert_hold(delivery.coordinate("reconcile_integration", **event), "")
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert delivery.coordinate("status")["prs"] == before


@pytest.mark.parametrize("change", [
    "unexpected advance", "dirty integration", "dirty worker", "moved worker", "moved parent",
    "changed scope", "revoked task", "missing authority", "changed owner", "another branch",
])
def test_preserve_both_checkouts_after_an_interrupted_fast_forward_when_the_task_or_integration_changed(
    *, delivery, interrupted_fast_forward, change,
):
    before = delivery.coordinate("status")["prs"]
    record = before["PR-2"]
    integration = Path(record["integration"]["path"])
    worker = Path(record["workers"]["2"]["path"])
    if change == "unexpected advance":
        git(integration, "commit", "--allow-empty", "-qm", "another advance")
    elif change == "dirty integration":
        (integration / "local").write_bytes(b"uncommitted work")
    elif change == "dirty worker":
        (worker / "local").write_bytes(b"uncommitted work")
    elif change == "moved worker":
        git(worker, "commit", "--allow-empty", "-qm", "another task commit")
    elif change == "moved parent":
        git(delivery.repo, "update-ref", "refs/remotes/origin/feature-1", "main")
    elif change == "changed scope":
        delivery.request["tasks"]["2"]["writes"] = ["other"]
    elif change == "revoked task":
        delivery.request["eligible"]["PR-2"] = [3]
    elif change == "missing authority":
        delivery.request["authorized"] = False
    elif change == "changed owner":
        delivery.request["prs"]["PR-2"]["owner"] = "another-owner"
    else:
        git(integration, "switch", "-qc", "foreign")
    state = checkout_state(delivery)
    assert_hold(delivery.coordinate("reconcile_integration", **interrupted_fast_forward), "")
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert delivery.coordinate("status")["prs"] == before
    assert checkout_state(delivery) == state


def test_stop_all_assignments_on_explicit_pause(delivery):
    delivery.request["clients"] = 1
    delivery.start()
    assert_hold(delivery.coordinate("pause", pr="PR-1", task=1, scope="global"), "paus")
    delivery.request["clients"] = 2
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert git(delivery.repo, "branch", "--list", "feature-2") == ""
    assert delivery.coordinate("status")["prs"]["PR-1"]["active"] == [1]


def test_preserve_edits_on_pause_and_keep_unconfirmed_workers_in_the_worktree_count(delivery):
    delivery.start({"PR-1": [1]})
    path = Path(delivery.workers[1]["path"])
    (path / "partial").write_bytes(b"unconfirmed")
    git(path, "add", "partial")
    before = reservations(delivery)
    assert sorted(map(len, before.values())) == [1, 2]
    assert_hold(delivery.coordinate("pause", pr="PR-1", task=1, scope="global"), "paus")
    reply = delivery.coordinate("account", pr="PR-1", task=1, stopped=False)
    assert_hold(reply, "worker")
    assert reservations(delivery) == before
    assert (path / "partial").read_bytes() == b"unconfirmed"
    assert git(path, "show", ":partial") == "unconfirmed"
    assert delivery.coordinate("status")["prs"]["PR-1"]["active"] == [1]


def test_resume_a_paused_run_only_after_every_worker_stops_and_authority_is_restored(delivery):
    delivery.describe({1: [1, 2], 2: [3]})
    delivery.request["clients"] = 2
    assert task_ids(delivery.start()) == [1, 2]
    before = reservations(delivery)
    assert_hold(delivery.coordinate("pause", pr="PR-1", task=1, scope="global"), "paus")
    assert delivery.coordinate("account", pr="PR-1", task=1, stopped=True)["status"] == "ok"
    assert_hold(delivery.coordinate("resume", pr="PR-1"), "worker")
    assert delivery.coordinate("account", pr="PR-1", task=2, stopped=True)["status"] == "ok"
    delivery.request["authorized"] = False
    assert_hold(delivery.coordinate("resume", pr="PR-1"), "author")
    delivery.request["authorized"] = True
    assert_hold(delivery.coordinate("dispatch"), "paus")
    resumed = delivery.coordinate("resume", pr="PR-1")
    assert resumed["status"] == "ok", resumed
    assert not resumed.get("started")
    restarted = delivery.coordinate("dispatch")
    assert task_ids(restarted) == [1, 2]
    assert reservations(delivery) == before
    assert task_ids(delivery.coordinate("dispatch")) == []
    assert [worker.get("attempt") for worker in restarted["started"]] == [2, 2]


def test_preserve_staged_edits_when_a_stopped_worker_checkout_cannot_be_reused(delivery):
    delivery.describe({1: [1]})
    delivery.start()
    path = Path(delivery.workers[1]["path"])
    (path / "partial").write_bytes(b"unreviewed")
    git(path, "add", "partial")
    before = reservations(delivery)
    assert_hold(delivery.coordinate("pause", pr="PR-1", task=1, scope="global"), "paus")
    accounted = delivery.coordinate("account", pr="PR-1", task=1, stopped=True)
    assert accounted["status"] == "ok", accounted
    assert_hold(delivery.coordinate("resume", pr="PR-1"), "clean")
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert reservations(delivery) == before
    assert git(path, "show", ":partial") == "unreviewed"
    assert (path / "partial").read_bytes() == b"unreviewed"


def release_checkout(*, delivery, worker, tip):
    owner = ["--run", worker["run"], "--item", worker["item"]]
    commands = [["reconcile", *owner, "--slot", slot] for slot in worker["helpers"]]
    commands.append(["cleanup", *owner, "--slot", worker["slot"], "--accepted-tip", tip, "--stopped"])
    for command in commands:
        receipt = subprocess.check_output(
            [sys.executable, LIFECYCLE, *command], cwd=delivery.repo, env=delivery.env, text=True, timeout=20,
        )
        assert json.loads(receipt)["status"] == "released", receipt
    assert worker["item"] not in reservations(delivery)
    assert not Path(worker["path"]).exists()


def release_completed_task(*, delivery, worker, tip):
    release_checkout(delivery=delivery, worker=worker, tip=tip)
    assert git(delivery.repo, "branch", "--list", worker["branch"]) == ""
    assert git(delivery.repo, "rev-parse", worker["destination"]) == tip


def complete_first_task_and_release_checkout(delivery):
    state = delivery.start()
    assert task_ids(state) == [1], state
    accepted = delivery.complete(1)
    delivery.done.append(1)
    delivery.write_plan()
    release_completed_task(delivery=delivery, worker=delivery.workers[1], tip=accepted["tip"])
    return accepted, Path(state["prs"]["PR-1"]["integration"]["path"])


def push_feature_branch(*, repo, tip):
    git(repo, "push", "-q", "-u", "origin", "feature-1")
    git(repo, "fetch", "-q", "origin")
    assert git(repo, "rev-parse", "origin/feature-1") == tip
    ref = "refs/heads/feature-1"
    assert git(repo, "ls-remote", "--refs", "origin", ref) == f"{tip}\t{ref}"


def add_origin(delivery):
    remote = delivery.repo.parent / "origin.git"
    git(delivery.repo, "init", "-q", "--bare", "--template=", "-b", "main", str(remote))
    git(delivery.repo, "remote", "add", "origin", str(remote))
    git(delivery.repo, "push", "-q", "origin", "main")


def pushed_feature(delivery):
    add_origin(delivery)
    delivery.describe({1: [1]})
    accepted, integration = complete_first_task_and_release_checkout(delivery)
    push_feature_branch(repo=delivery.repo, tip=accepted["tip"])
    return accepted, integration


def test_retry_a_pushed_branch_once_after_verifying_the_matching_draft_is_absent(delivery):
    accepted, _ = pushed_feature(delivery)
    proposal = publication(accepted)
    handoff = request_handoff(delivery, proposal)
    observed = {**handoff, "verified": True, "draft": None}
    assert_hold(delivery.coordinate("confirm", **observed), "")
    absent = {**observed, "draft_absent": True}
    for mismatch in ({"verified": False}, {"base": "foreign"}, {"branch": "foreign"}, {"tip": accepted["base_tip"]}):
        assert_hold(delivery.coordinate("confirm", **{**absent, **mismatch}), "")
    git(delivery.repo, "update-ref", "refs/remotes/origin/feature-1", "main")
    assert_hold(delivery.coordinate("confirm", **absent), "")
    assert_hold(delivery.coordinate("publish", **proposal), "reconcil")
    git(delivery.repo, "fetch", "-q", "origin")
    assert git(delivery.repo, "rev-parse", "origin/feature-1") == accepted["tip"]
    reconciled = delivery.coordinate("confirm", **absent)
    assert reconciled["status"] == "ok", reconciled
    assert not reconciled.get("handoff")
    assert request_handoff(delivery, proposal) == handoff
    assert_hold(delivery.coordinate("publish", **proposal), "reconcil")
    confirm_draft(delivery, handoff)
    assert not delivery.coordinate("publish", **proposal).get("handoff")


def test_publish_an_authorized_gate_fix_only_after_new_approval_checks_and_review(delivery):
    accepted, integration = pushed_feature(delivery)
    (integration / "feature-1.py").write_text("amount = 2\n")
    git(integration, "commit", "-qam", "Correct amount after gate")
    tip = git(integration, "rev-parse", "HEAD")
    assert git(integration, "rev-parse", "HEAD^") == accepted["tip"]
    change = {"pr": "PR-1", "base_tip": accepted["tip"], "tip": tip}
    assert_hold(delivery.coordinate("resume", **change, approved=False), "")
    resumed = delivery.coordinate("resume", **change, approved=True)
    assert resumed["status"] == "ok", resumed
    assert resumed["prs"]["PR-1"]["integration"]["tip"] == tip
    push_feature_branch(repo=delivery.repo, tip=tip)
    before = git(delivery.repo, "reflog", "show", "feature-1")
    assert_hold(delivery.coordinate("publish", **publication(accepted)), "")
    reviewed = publication({**accepted, **change})
    for stale in ({"approved": False}, {"base_tip": accepted["base_tip"]},
                  {"checks": accepted["tip"]}, {"review": approval(accepted)["review"]}):
        assert_hold(delivery.coordinate("publish", **{**reviewed, **stale}), "")
    handoff = request_handoff(delivery, reviewed)
    assert handoff["tip"] == tip
    assert handoff["base_tip"] == accepted["tip"]
    assert git(delivery.repo, "reflog", "show", "feature-1") == before
    assert git(delivery.repo, "rev-parse", "origin/feature-1") == tip


def test_resume_after_task_cleanup_only_when_the_integration_branch_contains_the_completed_work(delivery):
    delivery.describe({1: [1, 2]}, needs={2: [1]})
    accepted, integration = complete_first_task_and_release_checkout(delivery)
    assert_hold(delivery.coordinate("pause", pr="PR-1"), "paus")
    git(integration, "reset", "--keep", accepted["base_tip"])
    assert_hold(delivery.coordinate("resume", pr="PR-1"), "")
    assert_hold(delivery.coordinate("dispatch"), "paus")
    git(integration, "merge", "--ff-only", accepted["tip"])
    resumed = delivery.coordinate("resume", pr="PR-1")
    assert resumed["status"] == "ok", resumed
    assert resumed["prs"]["PR-1"]["completed"] == [1]
    assert not resumed["started"]
    delivery.request["eligible"] = {"PR-1": [2]}
    worker, = delivery.coordinate("dispatch")["started"]
    assert worker["task"] == 2
    assert git(worker["path"], "rev-parse", "HEAD") == accepted["tip"]
    assert delivery.workers[1]["item"] not in reservations(delivery)
    assert task_ids(delivery.coordinate("dispatch")) == []


@pytest.fixture
def confirmed_draft_after_cleanup(delivery):
    add_origin(delivery)
    delivery.request["clients"] = 1
    accepted, _ = complete_first_task_and_release_checkout(delivery)
    push_feature_branch(repo=delivery.repo, tip=accepted["tip"])
    plan = delivery.plan.read_text().replace("**PR-1**", "**[Done] PR-1**")
    delivery.plan.write_text(plan.replace("Tasks: 1. Depends on: none.", "Tasks: 1. Depends on: none. Branch: `feature-1`."))
    observed = confirm_draft(delivery, request_handoff(delivery, publication(accepted)))
    record = delivery.coordinate("status")["prs"]["PR-1"]
    release_checkout(delivery=delivery, worker=record["integration"], tip=accepted["tip"])
    assert reservations(delivery) == {}
    delivery.request["prs"]["PR-1"].update(
        status="open", tip=accepted["tip"], verified=True, draft_base=observed["base"], draft=observed["draft"],
    )
    return observed


@pytest.fixture
def released_draft(*, delivery, confirmed_draft_after_cleanup):
    assert_hold(delivery.coordinate("pause", pr="PR-1", scope="global"), "paus")
    return confirmed_draft_after_cleanup


@pytest.fixture
def retained_draft(delivery):
    assert task_ids(delivery.start()) == [1, 2]
    accepted = delivery.complete(1)
    observed = confirm_draft(delivery, request_handoff(delivery, publication(accepted)))
    delivery.done.append(1)
    delivery.request["prs"]["PR-1"].update(
        status="open", tip=accepted["tip"], verified=True, draft_base=observed["base"], draft=observed["draft"],
    )
    delivery.write_plan()
    assert_hold(delivery.coordinate("pause", pr="PR-2"), "paus")
    assert delivery.coordinate("account", pr="PR-2", task=2, stopped=True)["status"] == "ok"
    return observed


@pytest.mark.parametrize("change", [
    "pending", "pending with moved remote", "pending with missing draft", "pending without task authorization",
    "other pending PR", "missing draft", "different draft", "moved remote", "unauthorized",
])
def test_keep_the_run_paused_until_every_confirmed_draft_with_a_retained_checkout_is_current(*, delivery, retained_draft, change):
    pr = delivery.request["prs"]["PR-1"]
    if "pending" in change:
        pr["status"] = "pending"
        delivery.write_plan()
    if "moved remote" in change:
        git(delivery.repo, "update-ref", "refs/remotes/origin/feature-1", "main")
    elif "missing draft" in change:
        del pr["draft"]
    elif change == "different draft":
        pr["draft"] = 58
    elif change == "unauthorized":
        delivery.request["authorized"] = False
    elif change == "pending without task authorization":
        delivery.request["eligible"] = {"PR-2": [2]}
    event = {"pr": "PR-2"} if change == "other pending PR" else retained_draft
    before = delivery.coordinate("status")["prs"]
    assert Path(before["PR-1"]["integration"]["path"]).is_dir()
    slots = reservations(delivery)
    assert_hold(delivery.coordinate("resume", **event), "")
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert delivery.coordinate("status")["prs"] == before
    assert reservations(delivery) == slots


def test_resume_a_verified_draft_with_its_checkout_and_restart_only_the_unfinished_peer(*, delivery, retained_draft):
    before = delivery.coordinate("status")["prs"]
    assert Path(before["PR-1"]["integration"]["path"]).is_dir()
    resumed = delivery.coordinate("resume", **retained_draft)
    assert resumed["status"] == "ok", resumed
    assert resumed["prs"] == before
    assert not resumed.get("handoff")
    assert task_ids(resumed) == []
    delivery.request["eligible"] = {"PR-2": [2]}
    assert task_ids(delivery.coordinate("dispatch")) == [2]
    assert delivery.coordinate("status")["prs"]["PR-1"] == before["PR-1"]


@pytest.mark.parametrize("draft_fixture", ["confirmed_draft_after_cleanup", "released_draft"], ids=["ordinary", "paused"])
@pytest.mark.parametrize("eligible", [
    {"PR-2": [2]}, {"PR-1": []}, {"PR-1": [2]}, {"PR-1": [True]},
], ids=["missing PR", "empty", "unrelated task", "boolean task"])
def test_hold_open_draft_resume_without_authorization_for_the_completed_task(*, request, delivery, draft_fixture, eligible):
    observed = request.getfixturevalue(draft_fixture)
    before = delivery.coordinate("status")["prs"]
    delivery.request["eligible"] = eligible
    assert_hold(delivery.coordinate("resume", **observed), "")
    assert delivery.coordinate("status")["prs"] == before
    assert reservations(delivery) == {}
    if draft_fixture == "released_draft":
        assert_hold(delivery.coordinate("dispatch"), "paus")
    else:
        assert not (delivery.repo / ".git/delivery-payments/run.hold").exists()


def test_resume_a_confirmed_open_draft_after_cleanup_without_a_global_pause_or_new_handoff(*, delivery, confirmed_draft_after_cleanup):
    before = delivery.coordinate("status")["prs"]
    assert not (delivery.repo / ".git/delivery-payments/run.hold").exists()
    for _ in range(2):
        resumed = delivery.coordinate("resume", **confirmed_draft_after_cleanup)
        assert resumed["status"] == "ok", resumed
        assert resumed["prs"] == before
        assert not resumed.get("handoff")
        assert task_ids(resumed) == []
        assert reservations(delivery) == {}
    tip = confirmed_draft_after_cleanup["tip"]
    assert git(delivery.repo, "rev-parse", "feature-1") == tip
    assert git(delivery.repo, "ls-remote", "--refs", "origin", "refs/heads/feature-1") == f"{tip}\trefs/heads/feature-1"
    delivery.request["eligible"] = {"PR-2": [2]}
    assert task_ids(delivery.coordinate("dispatch")) == [2]
    assert task_ids(delivery.coordinate("dispatch")) == []
    assert delivery.coordinate("status")["prs"]["PR-1"] == before["PR-1"]


@pytest.mark.parametrize("changes", [
    {"verified": False}, {"draft": 58}, {"draft": None}, {"tip": "0" * 40}, {"base": "other"},
], ids=["unverified", "different draft", "absent draft", "stale tip", "wrong base"])
def test_hold_ordinary_resume_when_the_observation_disagrees_with_the_confirmed_draft(*, delivery, confirmed_draft_after_cleanup, changes):
    observed = {**confirmed_draft_after_cleanup, **changes}
    before = delivery.coordinate("status")["prs"]
    assert_hold(delivery.coordinate("resume", **observed), "")
    assert delivery.coordinate("status")["prs"] == before
    assert reservations(delivery) == {}


@pytest.mark.parametrize("change", [
    "authorization", "scope", "owner", "unfinished task", "pending", "missing draft", "local branch", "remote branch",
])
def test_hold_ordinary_resume_when_the_released_draft_lacks_current_confirmation(*, delivery, confirmed_draft_after_cleanup, change):
    pr = delivery.request["prs"]["PR-1"]
    if change == "authorization":
        delivery.request["authorized"] = False
    elif change == "scope":
        delivery.request["tasks"]["1"]["writes"] = ["other.py"]
    elif change == "owner":
        pr["owner"] = "other"
    elif change == "unfinished task":
        delivery.plan.write_text(delivery.plan.read_text().replace("### 1. [Done]", "### 1."))
    elif change == "pending":
        pr["status"] = "pending"
    elif change == "missing draft":
        del pr["draft"]
    elif change in ("local branch", "remote branch"):
        ref = "refs/heads/feature-1" if change == "local branch" else "refs/remotes/origin/feature-1"
        git(delivery.repo, "update-ref", ref, "main")
    before = delivery.coordinate("status")["prs"]
    assert_hold(delivery.coordinate("resume", **confirmed_draft_after_cleanup), "")
    assert delivery.coordinate("status")["prs"] == before
    assert reservations(delivery) == {}


def test_resume_a_released_confirmed_draft_once_before_starting_unrelated_work(*, delivery, released_draft):
    before = delivery.coordinate("status")["prs"]
    resumed = delivery.coordinate("resume", **released_draft)
    assert resumed["status"] == "ok", resumed
    assert resumed["prs"] == before
    assert not resumed.get("handoff")
    assert task_ids(resumed) == []
    assert reservations(delivery) == {}
    delivery.request["eligible"] = {"PR-2": [2]}
    assert task_ids(delivery.coordinate("dispatch")) == [2]
    assert task_ids(delivery.coordinate("dispatch")) == []


@pytest.mark.parametrize("change", [
    "draft", "draft_base", "owner", "branch", "verified", "tip", "missing draft", "unfinished task",
    "local branch", "remote branch",
])
def test_keep_a_released_draft_paused_when_its_record_cannot_be_confirmed(*, delivery, released_draft, change):
    pr = delivery.request["prs"]["PR-1"]
    if change == "unfinished task":
        delivery.plan.write_text(delivery.plan.read_text().replace("### 1. [Done]", "### 1."))
    elif change == "missing draft":
        del pr["draft"]
    elif change in ("local branch", "remote branch"):
        ref = "refs/heads/feature-1" if change == "local branch" else "refs/remotes/origin/feature-1"
        git(delivery.repo, "update-ref", ref, "main")
    else:
        pr[change] = {
            "draft": 58, "draft_base": "other", "owner": "other", "branch": "other",
            "verified": False, "tip": delivery.request["tip"],
        }[change]
    before = delivery.coordinate("status")["prs"]
    assert_hold(delivery.coordinate("resume", **released_draft), "")
    assert_hold(delivery.coordinate("dispatch"), "paus")
    assert delivery.coordinate("status")["prs"] == before
    assert reservations(delivery) == {}


@pytest.fixture
def rejected_candidate(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]})
    assert task_ids(delivery.start({"PR-1": [1], "PR-2": [2]})) == [1, 2]
    assert delivery.finish(1)["status"] == "ok"
    candidate = delivery.prepare(1)
    review = {**approval(candidate)["review"], "verdict": "FAIL"}
    refused = delivery.coordinate("integrate", **{**approval(candidate), "review": review})
    assert_hold(refused, "review")
    assert refused["prs"]["PR-1"]["pending"] == [1]
    assert refused["prs"]["PR-1"]["candidate"] == candidate
    return candidate


@pytest.mark.parametrize("action, fields", [
    ("finish", {"attempt": 1}),
    ("finish", {}),
    ("finish", {"attempt": 2.0}),
    ("finish", {"attempt": 3}),
    ("fail", {"scope": "local", "attempt": 1}),
    ("fail", {"scope": "shared", "attempt": 1}),
    ("fail", {"scope": "unknown", "attempt": 1}),
    ("account", {"stopped": True, "attempt": 1}),
], ids=["late-finish", "missing-attempt", "fractional-type", "future-attempt",
        "local-failure", "shared-failure", "unknown-failure", "late-stop"])
def test_keep_the_revised_assignment_active_when_a_notice_cannot_identify_it(*, delivery, rejected_candidate, action, fields):
    revised = delivery.coordinate("revise", **rejected_candidate)
    assert revised["prs"]["PR-1"]["active"] == [1]
    if action == "account":
        assert_hold(delivery.coordinate("pause", pr="PR-1"), "paus")
    notice = dict(fields)
    if action == "finish":
        notice["tip"] = rejected_candidate["tip"]
    reply = delivery.coordinate(action, pr="PR-1", task=1, **notice)
    assert delivery.coordinate("status")["prs"] == revised["prs"]
    if action == "fail":
        assert delivery.coordinate("dispatch")["status"] == "ok"
    assert_hold(reply, "attempt")


def test_reject_previous_notices_and_launch_receipts_after_retrying_the_same_checkout(delivery):
    delivery.describe({1: [1]})
    previous, = delivery.start()["started"]
    failure = delivery.coordinate("fail", pr="PR-1", task=1, scope="local")
    assert failure["prs"]["PR-1"]["failed"] == 1
    assert delivery.coordinate("retry", pr="PR-1", task=1)["status"] == "ok"
    restarted = delivery.coordinate("dispatch")
    current, = restarted["started"]
    delivery.request["active"] = [previous]
    assert launch_probe(delivery, 1) == ("held", False)
    assert_hold(delivery.coordinate("fail", pr="PR-1", task=1, scope="local", attempt=1), "attempt")
    assert delivery.coordinate("status")["prs"] == restarted["prs"]
    assert previous["attempt"] == 1 and current["attempt"] == 2
    delivery.request["active"] = [current]
    assert launch_probe(delivery, 1) == ("finished", True)
    stopped = delivery.coordinate("fail", pr="PR-1", task=1, scope="local", attempt=current["attempt"])
    assert stopped["prs"]["PR-1"]["failed"] == 1


@pytest.mark.parametrize("change", ["finished", "failed", "held peer", "missing checkpoint", "helpers", "owner", "scope"])
def test_withhold_heavy_work_when_the_saved_assignment_no_longer_authorizes_it(*, delivery, change):
    delivery.describe({1: [1, 2]})
    worker, peer = delivery.start()["started"]
    if change == "finished":
        assert delivery.finish(1)["status"] == "ok"
        worker["tip"] = git(worker["path"], "rev-parse", "HEAD")
    elif change in ("failed", "held peer"):
        task = 1 if change == "failed" else 2
        failure = delivery.coordinate("fail", pr="PR-1", task=task, scope="local")
        assert failure["prs"]["PR-1"]["failed"] == task
    elif change == "missing checkpoint":
        (delivery.repo / ".git/delivery-payments/PR-1.json").unlink()
    elif change == "helpers":
        worker["helpers"] = []
    elif change == "owner":
        worker["owner"] = delivery.request["prs"]["PR-1"]["owner"] = "replacement"
    elif change == "scope":
        worker["scope"] = delivery.request["tasks"]["1"] = {**worker["scope"], "writes": ["different.py"]}
    delivery.request["active"] = [worker, peer]
    assert launch_probe(delivery, 1) == ("held", False)


def test_return_the_rejected_assignment_once_and_integrate_only_after_fresh_review(*, delivery, rejected_candidate):
    slots = reservations(delivery)
    revised = delivery.coordinate("revise", **rejected_candidate)
    assert revised["status"] == "ok", revised
    record = revised["prs"]["PR-1"]
    assert record["active"] == [1] and record["pending"] == []
    assert not record.get("candidate")
    worker, = revised["started"]
    assert worker == record["workers"]["1"]
    assert worker["path"] == delivery.workers[1]["path"]
    assert worker["tip"] == rejected_candidate["tip"]
    assert reservations(delivery) == slots
    assert_hold(delivery.coordinate("revise", **rejected_candidate), "")
    assert_hold(delivery.coordinate("integrate", **approval(rejected_candidate)), "")
    assert delivery.coordinate("status")["prs"] == revised["prs"]
    path = Path(worker["path"])
    (path / "feature-1.py").write_text("amount = 42\n")
    git(path, "commit", "-qam", "Correct rejected amount")
    tip = git(path, "rev-parse", "HEAD")
    assert worker.get("attempt") == 2
    notice = {"pr": "PR-1", "task": 1, "tip": tip, "attempt": worker["attempt"]}
    finished = delivery.coordinate("finish", **notice)
    assert finished["status"] == "ok"
    replay = delivery.coordinate("finish", **notice)
    assert replay["status"] == "ok" and replay["prs"] == finished["prs"]
    corrected = delivery.prepare(1)
    assert corrected == {**rejected_candidate, "tip": tip}
    assert_hold(delivery.coordinate("integrate", **approval(rejected_candidate)), "")
    stale_review = {**approval(corrected), "review": approval(rejected_candidate)["review"]}
    assert_hold(delivery.coordinate("integrate", **stale_review), "")
    assert git(delivery.repo, "rev-parse", "feature-1") == rejected_candidate["base_tip"]
    integrated = delivery.integrate(corrected)
    assert integrated["prs"]["PR-1"]["completed"] == [1]
    assert git(delivery.repo, "rev-parse", "feature-1") == tip
    assert_hold(delivery.coordinate("integrate", **approval(corrected)), "")


@pytest.mark.parametrize("change", [
    "tip", "base_tip", "task", "pr", "authorization", "eligibility", "scope", "conflict",
    "clients", "headroom", "pause", "moved base",
])
def test_hold_revision_without_changing_the_candidate_or_checkouts(*, delivery, rejected_candidate, change):
    event = rejected_candidate.copy()
    if change in ("tip", "base_tip", "task", "pr"):
        event[change] = {"tip": event["base_tip"], "base_tip": event["tip"], "task": 2, "pr": "PR-2"}[change]
    elif change == "authorization":
        delivery.request["authorized"] = False
    elif change == "eligibility":
        delivery.request["eligible"] = {"PR-2": [2]}
    elif change == "scope":
        delivery.request["tasks"]["1"]["writes"] = ["other.py"]
    elif change == "conflict":
        delivery.request["tasks"]["3"]["callers"] = ["feature-1.py"]
        delivery.request["eligible"]["PR-3"] = [3]
        assert task_ids(delivery.coordinate("dispatch")) == [3]
    elif change == "clients":
        delivery.request["clients"] = 1
    elif change == "headroom":
        delivery.headroom(NO_GO)
    elif change == "pause":
        assert_hold(delivery.coordinate("pause", pr="PR-1"), "paus")
    elif change == "moved base":
        integration = delivery.coordinate("status")["prs"]["PR-1"]["integration"]
        git(integration["path"], "commit", "--allow-empty", "-qm", "Move integration base")
    before = checkout_state(delivery)
    records = delivery.coordinate("status")["prs"]
    assert_hold(delivery.coordinate("revise", **event), "")
    assert delivery.coordinate("status")["prs"] == records
    assert checkout_state(delivery) == before
