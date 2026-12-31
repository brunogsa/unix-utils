import fcntl
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
from copy import copy
from pathlib import Path
from threading import Barrier

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scheduler_support import (
    CPU_COUNTS, Delivery, GO, HARNESS_ROOT, LIFECYCLE, NO_GO, SCHEDULER, UNKNOWN,
    approval, assert_held, assert_hold, assert_isolated, checkout_state, child_delivery,
    executable, git, interrupt_checkpoint_write, launch_probe, linux_capacity,
    race, repository, reservations, task_ids, write_hidden_draft,
    FAKE_MACHINE as FAKE_MACHINE,
    support as support,
    delivery_fixture as delivery_fixture,
    headroom_launcher as headroom_launcher,
    interrupted_rebase_fixture as interrupted_rebase_fixture,
    pending_sibling_fixture as pending_sibling_fixture,
    scheduler_seed as scheduler_seed,
)


def test_start_independent_pull_requests_together_in_separate_worktrees_with_separate_indexes(delivery):
    reply = delivery.tick()
    assert task_ids(reply) == [1, 2]
    assert_isolated(delivery.repo, reply["started"])
    first, second = reply["started"]
    (Path(first["path"]) / "index-test").touch()
    git(first["path"], "add", "index-test")
    assert git(first["path"], "diff", "--cached", "--name-only") == "index-test"
    assert git(second["path"], "diff", "--cached", "--name-only") == ""
    assert git(delivery.repo, "status", "--porcelain") == ""


def test_start_concurrent_pull_requests_from_their_different_verified_bases(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={3: [1]})
    tip = delivery.publish(1)
    reply = delivery.tick()
    assert task_ids(reply) == [2, 3]
    root, child = reply["started"]
    assert git(root["path"], "rev-parse", "HEAD") == delivery.request["tip"]
    assert git(child["path"], "rev-parse", "HEAD") == tip


def test_give_one_newly_ready_branch_its_own_worktree_while_another_branch_is_still_running(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={3: [2]})
    first = delivery.tick()
    assert task_ids(first) == [1, 2]
    delivery.publish(2)
    next_tick = delivery.tick()
    assert task_ids(next_tick) == [3]
    assert_isolated(delivery.repo, [first["started"][0], *next_tick["started"]])


def test_run_disjoint_tasks_within_one_pull_request_under_one_owner(delivery):
    delivery.describe({1: [4, 2]})
    reply = delivery.tick()
    assert task_ids(reply) == [4, 2]
    assert {worker["owner"] for worker in reply["started"]} == {"owner-1"}
    assert_isolated(delivery.repo, reply["started"])


def test_release_newly_ready_work_when_one_worker_finishes_while_another_still_runs(delivery):
    delivery.describe({1: [1, 2, 3]}, needs={3: [2]})
    first = delivery.tick()
    assert task_ids(first) == [1, 2]
    delivery.request["active"].pop()
    delivery.done.append(2)
    assert task_ids(delivery.tick()) == [3]
    assert task_ids(delivery.tick()) == []


@pytest.mark.parametrize("notices", [[1, 2], [2, 1]])
def test_choose_the_same_ready_tasks_in_plan_order_when_completion_notices_arrive_out_of_order(delivery, notices):
    delivery.describe({1: [1, 2, 9, 6]}, needs={9: [1], 6: [2]})
    delivery.request["clients"] = 2
    assert task_ids(delivery.tick()) == [1, 2]
    delivery.request["active"].clear()
    delivery.done.extend(notices)
    delivery.request["completed"] = notices
    assert task_ids(delivery.tick()) == [9, 6]


def test_start_a_ready_child_while_an_unrelated_pull_request_in_an_earlier_diagram_round_is_still_running(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={3: [1]})
    assert task_ids(delivery.tick()) == [1, 2]
    delivery.publish(1)
    delivery.request["clients"] = 2
    assert task_ids(delivery.tick()) == [3]


def test_start_a_fifth_independent_worktree_when_client_and_machine_capacity_permit(delivery):
    delivery.describe({number: [number] for number in range(1, 6)})
    delivery.request["clients"] = 5
    reply = delivery.tick()
    assert task_ids(reply) == [1, 2, 3, 4, 5]
    assert_isolated(delivery.repo, reply["started"])


def test_start_the_fourth_layer_on_the_third_open_branches_tip(delivery):
    delivery.describe({n: [n] for n in range(1, 5)}, parents={2: [1], 3: [2], 4: [3]})
    delivery.publish(1)
    delivery.publish(2)
    third = delivery.publish(3)

    reply = delivery.tick()

    assert task_ids(reply) == [4]
    child, = reply["started"]
    assert child["base"] == "feature-3"
    assert git(child["path"], "rev-parse", "HEAD") == third


def test_wait_for_a_gate_linked_only_from_the_pull_request_then_start_once(delivery):
    delivery.write_plan()
    tasks, _, _ = delivery.plan.read_text().partition("## PR Breakdown")
    plan = tasks + """### 3. Review inventory

**Depends on**: none

## PR Breakdown

### PR-1. Update billing

**Tasks**:
- [Task 1](#task-1)

**Dependencies**:
- [Task 3](#task-3)

### PR-2. Update shipping

**Tasks**:
- [Task 2](#task-2)

**Dependencies**:
- none
"""
    delivery.plan.write_text(plan)
    reply = delivery.invoke("tick")
    assert task_ids(reply) == [2]
    assert_held(reply, 1, "3")
    delivery.request["active"].extend(reply["started"])
    delivery.plan.write_text(plan.replace("### 3. Review", "### 3. [Done] Review"))
    released = delivery.invoke("tick")
    assert task_ids(released) == [1]
    delivery.request["active"].extend(released["started"])
    assert task_ids(delivery.invoke("tick")) == []


@pytest.mark.parametrize("current", [False, True], ids=["stale", "current"])
def test_dispatch_requires_verified_approval_for_the_current_revision(delivery, current):
    delivery.request["tasks"]["1"]["requires"] = ["inventory"]
    tip = delivery.request["tip"]
    git(delivery.repo, "commit", "--allow-empty", "-qm", "Update inventory")
    delivery.request["tip"] = git(delivery.repo, "rev-parse", "HEAD")
    git(delivery.repo, "update-ref", "refs/remotes/origin/main", delivery.request["tip"])
    delivery.request["gates"]["inventory"] = {
        "approved": True, "verified": True, "revision": delivery.request["tip"] if current else tip,
    }

    reply = delivery.tick()

    assert task_ids(reply) == ([1, 2] if current else [2])
    if not current:
        assert_held(reply, 1, "gate")


def check_ownership_conflict(delivery, first, second):
    delivery.describe({1: [1], 2: [2], 3: [3]})
    delivery.request["tasks"]["1"]["writes"] = [first]
    delivery.request["tasks"]["2"]["writes"] = [second]
    delivery.request["clients"] = 1
    assert task_ids(delivery.tick()) == [1]
    delivery.request["clients"] = 3
    reply = delivery.tick()
    assert task_ids(reply) == [3]
    assert_held(reply, 2, "conflict")


@pytest.mark.parametrize("first, second", [
    ("billing", "billing/invoice.py"),
    ("billing/invoice.py", "billing"),
])
def test_directory_ownership_conflicts_with_nested_edits_in_either_order(delivery, first, second):
    check_ownership_conflict(delivery, first, second)


@pytest.mark.parametrize("existing, proposed", [
    ("billing/invoice.py", "billing/INVOICE.py"),
    ("billing", "BILLING/invoice.py"),
    ("billing/draft.py", "BILLING/DRAFT.py"),
    pytest.param("billing/café.py", "billing/CAFE\u0301.py", id="equivalent-unicode-future-leaf"),
])
def test_hold_case_alias_edits_to_an_owned_file_directory_or_future_leaf(delivery, existing, proposed):
    directory = delivery.repo / "billing"
    directory.mkdir()
    (directory / "invoice.py").touch()
    alias = delivery.repo / "BILLING"
    if not alias.exists():
        pytest.skip("The temporary volume treats BILLING and billing as distinct directories")
    assert alias.samefile(directory)
    assert (directory / "INVOICE.py").samefile(directory / "invoice.py")
    check_ownership_conflict(delivery, existing, proposed)


def test_allow_four_open_layers_and_hold_the_fifth_without_blocking_a_separate_chain(delivery):
    delivery.describe({n: [n] for n in range(1, 7)}, parents={2: [1], 3: [2], 4: [3], 5: [4]})
    for parent in (1, 2, 3, 4):
        delivery.publish(parent)
    reply = delivery.tick()
    assert task_ids(reply) == [6]
    assert_held(reply, 5, "layer")


def test_keep_sibling_branches_separate_when_they_share_a_verified_parent(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={2: [1], 3: [1]})
    parent = delivery.publish(1)
    reply = delivery.tick()
    assert task_ids(reply) == [2, 3]
    left, right = reply["started"]
    assert left["branch"] != right["branch"]
    git(left["path"], "commit", "--allow-empty", "-qm", "left only")
    assert git(right["path"], "rev-parse", "HEAD") == parent
    assert git(delivery.repo, "rev-parse", "feature-1") == parent


def test_base_a_child_draft_on_its_first_open_parent_and_include_both_verified_tips_only_in_the_child(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={3: [2, 1]})
    first = delivery.publish(2)
    second = delivery.publish(1)
    reply = delivery.tick()
    assert task_ids(reply) == [3]
    child, = reply["started"]
    assert child["base"] == "feature-2"
    for tip in (first, second):
        git(child["path"], "merge-base", "--is-ancestor", tip, "HEAD")
    assert git(delivery.repo, "rev-parse", "feature-2") == first
    assert git(delivery.repo, "rev-parse", "feature-1") == second
    assert git(delivery.repo, "rev-parse", "main") == delivery.request["tip"]


@pytest.mark.parametrize("mode", ["native", "stacked-by-task"])
def test_keep_native_stacks_and_stacks_by_task_sequential(delivery, mode):
    delivery.describe({1: [1, 2], 2: [3]}, parents={2: [1]})
    delivery.request["mode"] = "native" if mode == "native" else "merge"
    delivery.request["stacked_by_task"] = mode == "stacked-by-task"
    assert task_ids(delivery.tick()) == [1]
    assert task_ids(delivery.tick()) == []


def linear_plan(delivery):
    delivery.describe({1: [1], 2: [2]}, parents={2: [1]})
    delivery.request["mode"] = "auto"
    executable(delivery.repo.parent / "gh", '#!/bin/sh\n[ "$*" = "stack --help" ]\n')


def test_keep_merge_mode_for_this_plans_linear_projection_with_the_stack_extension_installed(delivery):
    linear_plan(delivery)
    delivery.request["force_merge"] = True
    reply = delivery.tick()
    assert reply["mode"] == "merge"
    assert task_ids(reply) == [1]


def test_keep_this_plans_merge_mode_on_resume_after_rebuilding_a_linear_projection(delivery):
    linear_plan(delivery)
    delivery.request["force_merge"] = True
    assert delivery.tick()["mode"] == "merge"
    delivery.plan.unlink()
    delivery.request["event"] = "resume"
    reply = delivery.tick()
    assert reply["mode"] == "merge"
    assert task_ids(reply) == []


def test_preserve_automatic_stack_selection_for_unrelated_plans(delivery):
    linear_plan(delivery)
    assert delivery.tick()["mode"] == "native"


@pytest.mark.parametrize("missing", ["authorization", "absent", "refused", "unverified"])
def test_withhold_dispatch_without_authorization_or_an_approved_gate_result(delivery, missing):
    delivery.request["authorized"] = missing != "authorization"
    delivery.request["tasks"]["1"]["requires"] = ["inventory"]
    if missing != "absent":
        delivery.request["gates"]["inventory"] = {
            "approved": missing != "refused", "verified": missing != "unverified", "revision": delivery.request["tip"],
        }
    reply = delivery.tick()
    assert task_ids(reply) == ([] if missing == "authorization" else [2])
    assert_held(reply, 1, "authoriz" if missing == "authorization" else "gate")


@pytest.mark.parametrize("scope", ["writes", "callers", "outputs"])
def test_hold_conflicting_edits_to_shared_paths_or_callers_even_across_different_branches(delivery, scope):
    delivery.describe({1: [1], 2: [2], 3: [3]})
    for task in ("1", "2"):
        delivery.request["tasks"][task][scope] = ["billing.py"]
    delivery.request["clients"] = 1
    assert task_ids(delivery.tick()) == [1]
    delivery.request["clients"] = 3
    reply = delivery.tick()
    assert task_ids(reply) == [3]
    assert_held(reply, 2, "conflict")


@pytest.mark.parametrize("unknown", [None, []])
def test_hold_assignments_when_write_ownership_cannot_be_verified(delivery, unknown):
    delivery.request["tasks"]["1"]["writes"] = unknown
    reply = delivery.tick()
    assert task_ids(reply) == [2]
    assert_held(reply, 1, "ownership")


def test_refuse_a_second_owner_for_the_same_pull_request(delivery):
    delivery.describe({1: [1, 2]})
    delivery.request["clients"] = 1
    assert task_ids(delivery.tick()) == [1]
    delivery.request["prs"]["PR-1"]["owner"] = "replacement"
    delivery.request["clients"] = 2
    reply = delivery.tick()
    assert task_ids(reply) == []
    assert_held(reply, 2, "owner")


def test_wait_for_every_required_parent_before_starting_the_child(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={3: [1, 2]})
    delivery.publish(1)
    reply = delivery.tick()
    assert task_ids(reply) == [2]
    assert_held(reply, 3, "pr-2")


@pytest.mark.parametrize("change", ["local", "pushed", "draft"])
def test_hold_a_child_when_a_parent_tip_moves_or_its_draft_targets_the_wrong_branch(delivery, change):
    delivery.describe({1: [1], 2: [2]}, parents={2: [1]})
    delivery.publish(1)
    if change == "draft":
        delivery.request["prs"]["PR-1"]["draft_base"] = "unrelated"
    else:
        ref = "refs/heads/feature-1" if change == "local" else "refs/remotes/origin/feature-1"
        git(delivery.repo, "update-ref", ref, delivery.request["tip"])
    reply = delivery.tick()
    assert task_ids(reply) == []
    assert_held(reply, 2, "draft" if change == "draft" else "tip")


def test_hold_a_failed_pull_request_and_its_descendants_while_unrelated_verified_work_continues(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3], 4: [4]}, parents={2: [1], 3: [2]})
    delivery.request["prs"]["PR-1"]["status"] = "failed"
    reply = delivery.tick()
    assert task_ids(reply) == [4]
    assert_held(reply, 1, "fail")
    assert_held(reply, 2, "pr-1")
    assert_held(reply, 3, "pr-2")


def occupy_worktrees(delivery, count):
    result = subprocess.run(
        [sys.executable, LIFECYCLE, "reserve", "--run", "orders", "--item", "reports", "--helpers", str(count - 1)],
        cwd=delivery.repo, env=delivery.env, text=True, capture_output=True, check=True,
    )
    receipt = json.loads(result.stdout)
    assert receipt["status"] == "reserved"
    assert len(receipt["slots"]) == count
    return receipt["slots"]


def test_never_fall_back_to_the_main_checkout_when_one_ready_branch_lacks_an_isolated_worktree(delivery):
    occupy_worktrees(delivery, 62)
    (delivery.repo / "invoices").write_text("local edits")
    git(delivery.repo, "add", "invoices")
    before = (delivery.repo / ".git/index").read_bytes()
    reply = delivery.tick()
    assert task_ids(reply) == [1]
    assert_held(reply, 2, "worktree")
    assert (delivery.repo / ".git/index").read_bytes() == before
    assert (delivery.repo / "invoices").read_text() == "local edits"
    assert_isolated(delivery.repo, reply["started"])


def test_run_heavy_work_in_the_child_at_the_recorded_merge_of_both_parents(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={3: [2, 1]})
    delivery.publish(2)
    delivery.publish(1)
    child, = delivery.tick()["started"]
    result = delivery.heavy(3, sys.executable, "-c", "from pathlib import Path; Path('observed').touch()")
    assert (result["status"], result["exit"]) == ("finished", 0), result
    assert (Path(child["path"]) / "observed").is_file()
    assert git(child["path"], "rev-parse", "HEAD") == child["tip"]


@pytest.mark.parametrize("observation", ["recorded", "stale", "forged"])
def test_run_heavy_work_only_at_a_recorded_task_commit_descended_from_the_reserved_base(delivery, observation):
    delivery.describe({1: [1]})
    worker, = delivery.tick()["started"]
    path = worker["path"]
    git(path, "commit", "--allow-empty", "-qm", "task progress")
    if observation == "forged":
        unrelated = git(path, "commit-tree", "HEAD^{tree}", "-m", "another history")
        git(path, "update-ref", "HEAD", unrelated)
    if observation != "stale":
        worker["tip"] = git(path, "rev-parse", "HEAD")
    if observation == "recorded":
        assert launch_probe(delivery, 1) == ("finished", True)
    else:
        assert launch_probe(delivery, 1) == ("held", False)
        assert delivery.observations() == ["check"]


def lease(directory, slot):
    directory.mkdir(mode=0o700, exist_ok=True)
    handle = (directory / str(slot)).open("a")
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return handle


def occupy_other_sessions(delivery, count):
    directory = delivery.home / ".unix-utils-pytest-slots"
    with ExitStack() as locks:
        for index in range(count):
            locks.enter_context(lease(directory, index))
        return launch_probe(delivery, 1)


def test_share_three_cpu_workers_across_sessions_on_five_logical_cpus_by_default(delivery):
    delivery.tick()
    assert occupy_other_sessions(delivery, 2) == ("finished", True)
    (delivery.home / "worker-1").unlink()
    assert occupy_other_sessions(delivery, 3) == ("held", False)


@pytest.mark.parametrize("away", ["0", "1"])
@pytest.mark.parametrize("cores", ["1", "2"])
def test_capacity_admission_holds_heavy_work_on_small_hosts(delivery, away, cores):
    delivery.env.update(FIXTURE_CPUS=cores, UNIX_UTILS_AWAY=away)
    delivery.tick()
    assert launch_probe(delivery, 1) == ("held", False)


@pytest.mark.parametrize(("away", "workers"), [("0", 6), ("1", 6)])
def test_capacity_admission_keeps_two_logical_cpus_free_across_sessions(delivery, away, workers):
    delivery.env.update(FIXTURE_CPUS="8", UNIX_UTILS_AWAY=away)
    delivery.tick()
    assert occupy_other_sessions(delivery, workers - 1) == ("finished", True)
    (delivery.home / "worker-1").unlink()
    assert occupy_other_sessions(delivery, workers) == ("held", False)


@pytest.mark.parametrize("result", [NO_GO, UNKNOWN, "unreadable", "failed"])
def test_start_no_worker_when_machine_capacity_is_insufficient_or_unknown(delivery, result):
    delivery.headroom(result)
    reply = delivery.tick()
    assert task_ids(reply) == []
    assert_held(reply, 1, "headroom")
    assert delivery.observations() == ["check"]
    assert git(delivery.repo, "worktree", "list", "--porcelain").count("worktree ") == 1


@pytest.mark.parametrize("resource", ["CPU", "memory", "disk"])
def test_hold_the_next_dispatch_when_cpu_memory_or_disk_headroom_drops_during_ramp_up(delivery, resource):
    delivery.headroom(GO, f'{NO_GO} reason="{resource} below threshold"')
    reply = delivery.tick()
    assert task_ids(reply) == [1]
    assert_held(reply, 2, resource.lower())
    assert delivery.observations() == ["check", "check"]


@pytest.mark.parametrize("result", [NO_GO, "stalled", "failed", "unreadable"])
def test_hold_heavy_work_when_the_headroom_check_refuses_times_out_fails_or_returns_an_unreadable_result_after_dispatch(delivery, result):
    delivery.describe({1: [1]})
    delivery.tick()
    delivery.headroom(result)
    assert launch_probe(delivery, 1) == ("held", False)
    assert delivery.observations() == ["check", "check"]


def test_stop_retrying_at_the_configured_limit_and_report_the_hold_without_interrupting_workers_or_repeating_completed_work(delivery):
    delivery.describe({1: [1, 2, 3]})
    delivery.request["clients"] = 2
    assert task_ids(delivery.tick()) == [1, 2]
    delivery.done.append(1)
    delivery.request["active"].pop(0)
    running, = delivery.request["active"]
    path = Path(running["path"]) / "feature-2.py"
    path.write_text("in progress")
    delivery.request["attempts"] = 3
    delivery.headroom(NO_GO, NO_GO, NO_GO, GO)
    started = time.monotonic()
    reply = delivery.tick()
    elapsed = time.monotonic() - started
    assert task_ids(reply) == []
    assert_held(reply, 3, "headroom")
    assert reply["attempts"] == 3
    assert 0.02 <= elapsed < 10
    assert delivery.observations() == ["check"] * 5
    assert path.read_text() == "in progress"
    assert task_ids(delivery.tick()) == [3]


def test_recheck_headroom_and_start_queued_work_once_when_capacity_recovers_without_a_worker_completion(delivery):
    delivery.request["attempts"] = 3
    delivery.headroom(GO, NO_GO, GO)
    reply = delivery.tick()
    assert task_ids(reply) == [1, 2]
    assert delivery.observations() == ["check"] * 3
    assert task_ids(delivery.tick()) == []


def test_wait_for_a_free_client_slot_even_when_the_shared_cpu_budget_allows_another_worker(delivery):
    delivery.request["clients"] = 1
    first = delivery.tick()
    assert task_ids(first) == [1]
    assert_held(first, 2, "client")
    assert launch_probe(delivery, 1) == ("finished", True)
    assert task_ids(delivery.tick()) == []
    delivery.request["clients"] = 2
    assert task_ids(delivery.tick()) == [2]


def test_hold_a_cpu_worker_when_another_session_consumes_the_last_available_cpu_slot(delivery):
    delivery.tick()
    directory = delivery.home / ".unix-utils-pytest-slots"
    with lease(directory, 0), lease(directory, 1), lease(directory, 2):
        assert launch_probe(delivery, 1) == ("held", False)
    assert launch_probe(delivery, 1) == ("finished", True)


WAIT_FOR_RELEASE = """
import fcntl
import sys
from pathlib import Path

with Path(sys.argv[1]).open("a") as gate:
    Path(sys.argv[2]).touch()
    fcntl.flock(gate, fcntl.LOCK_EX)
"""


def test_grant_the_last_cpu_slot_to_exactly_one_of_two_racing_sessions_and_reuse_it_only_after_worker_exit(delivery):
    delivery.env["FIXTURE_CPUS"] = "3"
    delivery.tick()
    start = Barrier(2)
    release = delivery.home / "release"

    def contend(task):
        start.wait(timeout=10)
        marker = delivery.home / f"running-{task}"
        return delivery.heavy(task, sys.executable, "-c", WAIT_FOR_RELEASE, str(release), str(marker))

    with ThreadPoolExecutor(max_workers=2) as pool, release.open("a") as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
        sessions = [pool.submit(contend, task) for task in (1, 2)]
        finished, active = wait(sessions, timeout=10, return_when=FIRST_COMPLETED)
        assert len(finished) == 1
        loser, = finished
        winner, = active
        assert loser.result()["status"] == "held"
        deadline = time.monotonic() + 5
        while not list(delivery.home.glob("running-*")) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert len(list(delivery.home.glob("running-*"))) == 1
        assert launch_probe(delivery, 1) == ("held", False)
    assert winner.result()["status"] == "finished"
    assert launch_probe(delivery, 1) == ("finished", True)


def wait_for_marker(*, marker, job):
    deadline = time.monotonic() + 10
    while not marker.exists():
        if job.done():
            pytest.fail(f"Expected {marker} before {job.result()}")
        assert time.monotonic() < deadline, marker
        time.sleep(0.01)


@pytest.mark.parametrize("readings", [("waiting",), (NO_GO, "waiting")], ids=["first-check", "retry"])
def test_pause_during_a_headroom_check_prevents_the_waiting_worker_from_starting(*, delivery, readings):
    delivery.describe({1: [1]})
    worker, = delivery.start()["started"]
    delivery.request.update(active=[worker], attempts=len(readings), timeout_seconds=15)
    delivery.env.update(PROBE_PYTHON=sys.executable, WAIT_AT_PROBE=WAIT_FOR_RELEASE)
    delivery.headroom(*readings)
    with ThreadPoolExecutor(1) as pool, lease(delivery.home, "release"):
        waiting = pool.submit(launch_probe, delivery, 1)
        wait_for_marker(marker=delivery.home / "checking", job=waiting)
        assert_hold(delivery.coordinate("pause", pr="PR-1"), "paus")
        assert not (delivery.home / "worker-1").exists()
    assert waiting.result() == ("held", False)


def test_pause_and_account_for_a_peer_while_a_running_worker_keeps_the_last_cpu_slot_until_exit(delivery):
    delivery.describe({1: [1, 2]})
    delivery.env["FIXTURE_CPUS"] = "3"
    worker, peer = delivery.start()["started"]
    git(worker["path"], "commit", "--allow-empty", "-qm", "Task progress")
    delivery.request["active"] = [{**worker, "tip": git(worker["path"], "rev-parse", "HEAD")}, peer]
    marker = delivery.home / "running"
    release = delivery.home / "release"
    with ThreadPoolExecutor(1) as pool, lease(delivery.home, "release"):
        running = pool.submit(delivery.heavy, 1, sys.executable, "-c", WAIT_FOR_RELEASE, str(release), str(marker))
        wait_for_marker(marker=marker, job=running)
        assert_hold(delivery.coordinate("pause", pr="PR-1"), "paus")
        stopped = delivery.coordinate("account", pr="PR-1", task=2, stopped=True)
        assert stopped["prs"]["PR-1"]["active"] == [1]
        with pytest.raises(BlockingIOError):
            lease(delivery.home / ".unix-utils-pytest-slots", 0).close()
    assert running.result()["status"] == "finished"
    lease(delivery.home / ".unix-utils-pytest-slots", 0).close()


def estimate(cpu=1, memory_mib=512, slot=None):
    resources = {"cpu": cpu, "memory_mib": memory_mib}
    if slot is not None:
        resources["slot"] = slot
    return resources


@pytest.fixture
def estimated(delivery):
    delivery.headroom(f"{GO} mem_avail_mb=4096 min_mem_avail_mb=2048")
    response = delivery.start()
    assert task_ids(response) == [1, 2], response
    delivery.request["active"] = response["started"]
    delivery.request["estimates"] = {"1": estimate(), "2": estimate()}
    return delivery


def expect_unstarted(delivery, task):
    marker = delivery.home / f"worker-{task}"
    command = "from pathlib import Path; import sys; Path(sys.argv[1]).touch()"
    result = delivery.heavy(task, sys.executable, "-c", command, str(marker))
    assert result["status"] == "held", result
    assert result["exit"] is None
    assert result["reason"].strip()
    assert not marker.exists()


@pytest.fixture
def parallel_runner(estimated, tmp_path):
    checkout = Path(estimated.workers[1]["path"])
    harness = checkout / "configs/agents-cli"
    for relative in (
        "conftest.py", "run-tests.py", "scripts/check-test-readiness.py", "scripts/git_ignored.py",
        "lib/machine/machine_capacity.py", "lib/machine/admitted_pytest.py",
    ):
        destination = harness / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(HARNESS_ROOT / relative, destination)
    executable(harness / "scripts/check-machine-headroom.py",
               '#!/bin/sh\necho checked >> "$HOME/runner-checks"\necho HEADROOM=GO\n')
    (harness / "test_capacity.py").write_text(
        "import os, pathlib, fcntl\n"
        "def test_capacity(worker_id):\n"
        "    home = pathlib.Path.home()\n"
        "    count = os.environ['PYTEST_XDIST_WORKER_COUNT']\n"
        "    held = 0\n"
        "    for index in range(3):\n"
        "        with (home / '.unix-utils-pytest-slots' / str(index)).open('a') as slot:\n"
        "            try:\n"
        "                fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
        "            except BlockingIOError:\n"
        "                held += 1\n"
        "    (home / 'allocation').write_text(f'{worker_id} {count} {held}')\n"
    )
    remaining_path = estimated.env["PATH"].removeprefix(f"{tmp_path}:")
    estimated.env["PATH"] = f"{tmp_path}:{Path(sys.executable).parent}:{remaining_path}"
    estimated.env["PYTEST_XDIST_AUTO_NUM_WORKERS"] = "2"
    return checkout


def assert_one_worker(delivery, result):
    assert result == {"status": "finished", "exit": 0}, result
    assert (delivery.home / "allocation").read_text() == "gw0 1 1"
    assert occupy_other_sessions(delivery, 2) == ("finished", True)


def verify_overlap(delivery, first, second, independent):
    delivery.headroom(f"{GO} mem_avail_mb=4096 min_mem_avail_mb=2048")
    peer = copy(delivery)
    peer.request = {**delivery.request, "run": "invoices", "estimates": {"2": second}}
    delivery.request["estimates"] = {"1": first}
    delivery.request["active"] = delivery.start({"PR-1": [1]})["started"]
    peer.request["active"] = peer.start({"PR-2": [2]})["started"]
    assert task_ids({"started": delivery.request["active"]}) == [1]
    assert task_ids({"started": peer.request["active"]}) == [2]
    gate = delivery.home / "release"
    marker = delivery.home / "running"
    with ThreadPoolExecutor(1) as pool, lease(delivery.home, "release"):
        job = pool.submit(delivery.heavy, 1, sys.executable, "-c", WAIT_FOR_RELEASE, str(gate), str(marker))
        wait_for_marker(marker=marker, job=job)
        expect_unstarted(peer, 2)
        peer.request["estimates"]["2"] = independent
        assert launch_probe(peer, 2) == ("finished", True)
        (delivery.home / "worker-2").unlink()
    assert job.result() == {"status": "finished", "exit": 0}
    peer.request["estimates"]["2"] = second
    assert launch_probe(peer, 2) == ("finished", True)


class TestCapacityRepairs:
    def test_capacity_review_external_pytest_starts_only_the_one_available_worker(self, delivery):
        delivery.request["active"] = delivery.start()["started"]
        delivery.request["estimates"] = {"1": estimate()}
        delivery.headroom(f"{GO} mem_avail_mb=4096 min_mem_avail_mb=2048")
        checkout = Path(delivery.workers[1]["path"])
        (checkout / "test_workers.py").write_text(
            "import os, pathlib\n"
            "def test_workers():\n"
            "    (pathlib.Path.home() / 'workers').write_text(os.environ['PYTEST_XDIST_WORKER_COUNT'])\n"
        )
        slots = delivery.home / ".unix-utils-pytest-slots"
        with lease(slots, 0), lease(slots, 1):
            result = delivery.heavy(1, sys.executable, "-m", "pytest", "-n3", "test_workers.py", kind="xdist")
        assert result == {"status": "finished", "exit": 0}, result
        assert (delivery.home / "workers").read_text() == "1"

    @pytest.mark.parametrize("command", [
        (sys.executable, "-m", "pytest"), ("./configs/agents-cli/run-tests.py",),
    ], ids=["direct pytest", "checkout runner"])
    def test_hold_cpu_work_when_project_defaults_can_enable_parallel_pytest(self, estimated, parallel_runner, command):
        harness = parallel_runner / "configs/agents-cli"
        (harness / "pytest.ini").write_text("[pytest]\naddopts = -n auto\n")
        suite = harness / "test_serial.py"
        suite.write_text(
            "from pathlib import Path\n"
            "def test_serial(worker_id):\n"
            "    (Path.home() / 'worker').write_text(worker_id)\n"
        )
        marker = estimated.home / "worker"
        relative = str(suite.relative_to(parallel_runner))
        serial = (relative, "--", "-n0") if command == ("./configs/agents-cli/run-tests.py",) else ("-n0", relative)
        result = estimated.heavy(1, *command, *serial)
        assert result == {"status": "finished", "exit": 0}, result
        assert marker.read_text() == "master"
        marker.unlink()
        result = estimated.heavy(1, *command, relative)
        assert result["status"] == "held", result
        assert result["exit"] is None
        assert not marker.exists()

    @pytest.mark.parametrize("workers", ["auto", "8"])
    def test_bound_external_pytest_workers_by_the_request_and_the_reserved_cpus(self, estimated, workers):
        checkout = Path(estimated.workers[1]["path"])
        (checkout / "-test_budget.py").write_text(
            "import os, pathlib\n"
            "def test_workers():\n"
            "    (pathlib.Path.home() / 'workers').write_text(os.environ['PYTEST_XDIST_WORKER_COUNT'])\n"
            "def test_excluded():\n"
            "    raise AssertionError('The scheduler dropped the test filter')\n"
        )
        estimated.env["PYTEST_XDIST_AUTO_NUM_WORKERS"] = "2"
        for cpus, requested in [(2, "1"), (1, workers)]:
            estimated.request["estimates"]["1"] = estimate(cpu=cpus)
            result = estimated.heavy(
                1, sys.executable, "-m", "pytest", "-n", requested, "-k", "test_workers", "--", "-test_budget.py",
                kind="xdist",
            )
            assert result == {"status": "finished", "exit": 0}, result
            marker = estimated.home / "workers"
            assert marker.read_text() == "1"
            marker.unlink()

    @pytest.mark.parametrize("source", ["PYTEST_ADDOPTS", "pytest.ini"])
    @pytest.mark.parametrize("workers", ["auto", "8"])
    def test_preserve_stricter_configured_worker_limits(self, estimated, source, workers):
        checkout = Path(estimated.workers[1]["path"])
        (checkout / "test_workers.py").write_text(
            "import os, pathlib\n"
            "def test_workers():\n"
            "    (pathlib.Path.home() / 'workers').write_text(os.environ['PYTEST_XDIST_WORKER_COUNT'])\n"
        )
        if source == "PYTEST_ADDOPTS":
            estimated.env["PYTEST_ADDOPTS"] = "--maxprocesses=1"
        else:
            (checkout / "pytest.ini").write_text("[pytest]\naddopts = --maxprocesses=1\n")
        estimated.env["PYTEST_XDIST_AUTO_NUM_WORKERS"] = "3"
        estimated.request["estimates"]["1"] = estimate(cpu=2)
        result = estimated.heavy(1, sys.executable, "-m", "pytest", "-n", workers, "test_workers.py", kind="xdist")
        assert result == {"status": "finished", "exit": 0}, result
        assert (estimated.home / "workers").read_text() == "1"

    @pytest.mark.parametrize(("workers", "expected"), [
        ("auto", "1"), ("logical", "1"), ("auto", "serial"),
    ], ids=["automatic project choice", "logical project choice", "serial environment choice"])
    def test_respect_automatic_worker_choices_within_the_reservation(self, estimated, workers, expected):
        checkout = Path(estimated.workers[1]["path"])
        (checkout / "test_workers.py").write_text(
            "import os, pathlib\n"
            "def test_workers():\n"
            "    count = os.environ.get('PYTEST_XDIST_WORKER_COUNT', 'serial')\n"
            "    (pathlib.Path.home() / 'workers').write_text(count)\n"
        )
        hook = checkout / "conftest.py"
        hook.write_text(
            "import os\n"
            "def pytest_xdist_auto_num_workers(config):\n"
            "    return int(os.environ['PROJECT_WORKERS'])\n"
        )
        estimated.request["estimates"]["1"] = estimate(cpu=2)
        marker = estimated.home / "workers"
        for requested, count in [("3", "2"), (expected, expected)]:
            if requested == "serial":
                hook.unlink()
                estimated.env["PYTEST_XDIST_AUTO_NUM_WORKERS"] = "0"
            else:
                estimated.env["PROJECT_WORKERS"] = requested
            result = estimated.heavy(
                1, sys.executable, "-m", "pytest", "-n", workers, "test_workers.py", kind="xdist",
            )
            assert result == {"status": "finished", "exit": 0}, result
            assert marker.read_text() == count
            marker.unlink()

    @pytest.mark.parametrize("membership", [
        "0::/limited", "2:cpu,cpuacct:/limited", "3:cpuset:/limited", "3:cpuset:/limited\n0::/jobs/checks",
    ], ids=["unmounted v2", "legacy CPU quota", "legacy CPU placement", "hybrid CPU placement"])
    def test_hold_work_when_linux_cpu_constraints_cannot_be_resolved(self, estimated, tmp_path, membership):
        linux_capacity.linux_cpu_files(tmp_path, quota="max 100000", placement="0-4", ancestor="max 100000")
        proc = tmp_path / "proc/self"
        (proc / "cgroup").write_text("1:name=systemd:/user.slice\n")
        assert launch_probe(estimated, 1) == ("finished", True)
        (estimated.home / "worker-1").unlink()
        if membership == "0::/limited":
            (proc / "mountinfo").write_text("31 22 0:27 / /proc rw - proc proc rw\n")
        (proc / "cgroup").write_text(membership + "\n")
        expect_unstarted(estimated, 1)

    def test_hold_work_when_capacity_drops_while_waiting_for_the_run_lock(self, delivery, tmp_path):
        delivery.request["active"] = delivery.start()["started"]
        delivery.request["timeout_seconds"] = 15
        delivery.env.update(PROBE_PYTHON=sys.executable, WAIT_AT_PROBE=WAIT_FOR_RELEASE)
        delivery.headroom("waiting", NO_GO)
        directory = delivery.repo / ".git/delivery-payments"
        (tmp_path / "sitecustomize.py").write_text(CPU_COUNTS + linux_capacity.LINUX_FILE_READS + """
import fcntl

flock = fcntl.flock
def observe_lock(handle, operation):
    descriptor = handle if isinstance(handle, int) else handle.fileno()
    lock = Path.cwd() / '.git/delivery-payments/coordinator.lock'
    if not operation & fcntl.LOCK_EX or not os.path.samestat(lock.stat(), os.fstat(descriptor)):
        return flock(handle, operation)
    try:
        return flock(handle, operation | fcntl.LOCK_NB)
    except BlockingIOError:
        (Path.home() / 'waiting-for-lock').touch()
        if operation & fcntl.LOCK_NB:
            raise
    return flock(handle, operation)

fcntl.flock = observe_lock
""")
        with ThreadPoolExecutor(1) as pool:
            with lease(delivery.home, "release"):
                job = pool.submit(launch_probe, delivery, 1)
                wait_for_marker(marker=delivery.home / "checking", job=job)
                coordinator = lease(directory, "coordinator.lock")
            with coordinator:
                wait_for_marker(marker=delivery.home / "waiting-for-lock", job=job)
        assert job.result() == ("held", False)


@pytest.mark.parametrize("competitor", [
    pytest.param(estimate(cpu=3), id="cpu"),
    pytest.param(estimate(slot="postgres"), id="exclusive-environment"),
])
def test_keep_worker_reservations_after_launcher_exit_until_make_finishes(estimated, competitor):
    estimated.request["estimates"] = {"1": estimate(slot="postgres"), "2": competitor}
    gate = estimated.home / "release"
    marker = estimated.home / "make-started"
    worker = estimated.home / "worker.py"
    worker.write_text(WAIT_FOR_RELEASE)
    makefile = estimated.home / "Makefile"
    makefile.write_text(f'check:\n\t"{sys.executable}" "{worker}" "{gate}" "{marker}"\n')
    command = [sys.executable, SCHEDULER, "heavy", "1", "cpu", "--", "make", "-f", makefile]
    with subprocess.Popen(
        command, cwd=estimated.repo, env=estimated.env, stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    ) as launcher:
        with ThreadPoolExecutor(1) as pool, lease(estimated.home, "release"):
            assert launcher.stdin is not None
            launcher.stdin.write(json.dumps(estimated.request))
            launcher.stdin.close()
            launcher.stdin = None
            job = pool.submit(launcher.wait, timeout=20)
            try:
                wait_for_marker(marker=marker, job=job)
            finally:
                launcher.kill()
            job.result()
            held = launch_probe(estimated, 2)
        launcher.communicate(timeout=10)
    assert held == ("held", False)
    assert launch_probe(estimated, 2) == ("finished", True)


class TestDirectPytestSerialAdmission:
    @pytest.mark.parametrize("override", [
        pytest.param(["-qn8"], id="attached-count"),
        pytest.param(["-qn", "8"], id="separate-count"),
    ])
    def test_refuses_clustered_parallel_override_before_serial_work_starts_workers(self, estimated, override):
        estimated.request["estimates"]["1"] = estimate(cpu=2)
        checkout = Path(estimated.workers[1]["path"])
        marker = checkout / "transports"
        (checkout / "conftest.py").write_text(
            "from pathlib import Path\n"
            "import pytest\n"
            "def pytest_configure(config):\n"
            "    Path('transports').write_text(str(len(config.option.tx)))\n"
            "    pytest.exit('Stopped before worker startup', returncode=0)\n"
        )
        (checkout / "test_orders.py").write_text("def test_orders():\n    pass\n")
        command = [sys.executable, "-m", "pytest", "-n0", *override, "test_orders.py"]
        result = subprocess.run(
            [sys.executable, SCHEDULER, "heavy", "1", "cpu", "--", *command],
            cwd=estimated.repo, env=estimated.env, input=json.dumps(estimated.request),
            capture_output=True, text=True, timeout=30,
        )

        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == {"status": "finished", "exit": pytest.ExitCode.USAGE_ERROR}, result.stderr
        assert not marker.exists(), marker.read_text()
        assert "serial" in result.stderr.lower()
        assert "xdist" in result.stderr.lower()


class TestManagedLaunchLimits:
    @pytest.fixture
    def direct_suite(self, estimated):
        suite = Path(estimated.workers[1]["path"]) / "test_payments.py"
        suite.write_text(
            "from pathlib import Path\n"
            "def test_payments():\n"
            "    (Path.home() / 'started').touch()\n"
        )
        return suite.name

    @pytest.mark.parametrize("kind, workers", [("cpu", "0"), ("xdist", "2")], ids=["serial", "parallel"])
    def test_holds_direct_pytest_without_an_estimate(self, estimated, direct_suite, kind, workers):
        del estimated.request["estimates"]
        result = estimated.heavy(1, sys.executable, "-m", "pytest", f"-n{workers}", direct_suite, kind=kind)

        assert result["status"] == "held", result
        assert result["exit"] is None
        assert not (estimated.home / "started").exists()

    @staticmethod
    @pytest.mark.parametrize("kind, options, workers", [
        pytest.param("cpu", ["-n0"], "0", id="serial"),
        pytest.param("xdist", ["-n2"], "2", id="parallel"),
        pytest.param("xdist", ["-n1", "-qn8"], "8", id="grouped-attached-raises-request"),
        pytest.param("xdist", ["-n1", "-qn", "8"], "8", id="grouped-separate-raises-request"),
        pytest.param("xdist", ["-n8", "-qn1"], "1", id="grouped-lowers-request"),
        pytest.param("cpu", ["-n1", "-qn0"], "0", id="grouped-disables-workers"),
        pytest.param("xdist", ["-qn8"], "8", id="grouped-only"),
    ])
    def test_reports_requested_and_estimated_workers_for_direct_pytest(
        estimated, direct_suite, kind, options, workers,
    ):
        command = [sys.executable, "-m", "pytest", *options, direct_suite]
        result = subprocess.run(
            [sys.executable, SCHEDULER, "heavy", "1", kind, "--", *command],
            cwd=estimated.repo, env=estimated.env, input=json.dumps(estimated.request),
            capture_output=True, text=True, timeout=30,
        )

        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == {"status": "finished", "exit": 0}, result.stderr
        assert (estimated.home / "started").exists()
        assert f"requested_workers={workers}" in result.stderr.split()
        assert "estimated_workers=1" in result.stderr.split()

    @pytest.mark.parametrize("source", ["override", "project"])
    def test_keeps_the_lower_pytest_worker_limit(self, estimated, parallel_runner, source):
        estimated.request["estimates"]["1"] = estimate(cpu=2)
        harness = parallel_runner / "configs/agents-cli"
        options = ["-o", "addopts=--maxprocesses=1"]
        if source == "project":
            (harness / "pytest.ini").write_text("[pytest]\naddopts = --maxprocesses=1\n")
            options = []
        result = estimated.heavy(
            1, "./configs/agents-cli/run-tests.py", "configs/agents-cli/test_capacity.py", "--", *options, "-n8",
            kind="xdist",
        )

        assert result == {"status": "finished", "exit": 0}, result
        assert (estimated.home / "allocation").read_text().split()[1] == "1"

    @pytest.mark.parametrize("kind, workers", [("cpu", "-n0"), ("xdist", "-n2")], ids=["cpu", "xdist"])
    def test_holds_a_runner_from_another_checkout(self, estimated, kind, workers):
        runner = estimated.repo / "configs/agents-cli/run-tests.py"
        runner.parent.mkdir(parents=True)
        executable(runner, '#!/bin/sh\ntouch "$HOME/foreign-launch"\n')
        result = estimated.heavy(1, str(runner), "test_payments.py", "--", workers, kind=kind)

        assert result["status"] == "held", result
        assert result["exit"] is None
        assert not (estimated.home / "foreign-launch").exists()


class TestPythonLaunchBoundaries:
    @pytest.mark.parametrize("options", [["-B", "-m", "pytest"], ["-Bmpytest"]], ids=["separate", "attached"])
    def test_holds_serial_pytest_without_an_estimate(self, estimated, options):
        del estimated.request["estimates"]
        suite = Path(estimated.workers[1]["path"]) / "test_payments.py"
        suite.write_text("from pathlib import Path\ndef test_payments():\n    (Path.home() / 'started').touch()\n")
        result = estimated.heavy(1, sys.executable, *options, "-n0", suite.name, kind="cpu")

        assert result["status"] == "held", result
        assert result["exit"] is None
        assert not (estimated.home / "started").exists()


class TestManagedWorkerEstimates:
    def test_hold_the_checkout_runner_before_launch_when_task_estimates_are_absent(self, estimated, parallel_runner):
        del estimated.request["estimates"]
        runner = parallel_runner / "configs/agents-cli/run-tests.py"
        result = estimated.heavy(1, str(runner), "configs/agents-cli/test_capacity.py", "--", "-n1", kind="xdist")

        assert result["status"] == "held", result
        assert result["exit"] is None
        assert not (estimated.home / "runner-checks").exists()


class TestSharedCapacity:
    def test_hold_a_command_when_fewer_cpu_slots_than_requested_are_available(self, estimated):
        estimated.request["estimates"]["1"] = estimate(cpu=2)
        directory = estimated.home / ".unix-utils-pytest-slots"
        with lease(directory, 0), lease(directory, 1):
            expect_unstarted(estimated, 1)
            assert launch_probe(estimated, 2) == ("finished", True)
        assert launch_probe(estimated, 1) == ("finished", True)

    def test_retain_edits_and_retry_only_the_unstarted_command_after_revising_memory(self, estimated):
        worker = estimated.workers[1]
        path = Path(worker["path"])
        checkpoint = estimated.repo / ".git/delivery-payments/PR-1.json"
        before = checkpoint.read_bytes()
        draft = path / "feature-1.py"
        draft.write_text("pending payment\n")
        estimated.request["estimates"]["1"] = estimate(memory_mib=4097, slot="postgres")
        command = [sys.executable, "-c", "from pathlib import Path; Path('started').open('a').write('run'); raise SystemExit(17)"]
        held = estimated.heavy(1, *command)
        assert held["status"] == "held", held
        assert held["exit"] is None and held["reason"]
        assert not (path / "started").exists()
        assert checkpoint.read_bytes() == before
        assert draft.read_text() == "pending payment\n"
        estimated.request["estimates"]["1"]["memory_mib"] = 512
        assert estimated.heavy(1, *command) == {"status": "finished", "exit": 17}
        assert (path / "started").read_text() == "run"
        assert draft.read_text() == "pending payment\n"
        assert checkpoint.read_bytes() == before
        estimated.request["estimates"]["2"] = estimate(cpu=3, slot="postgres")
        assert launch_probe(estimated, 2) == ("finished", True)

    @pytest.mark.parametrize("field", ["cpu", "memory_mib"])
    @pytest.mark.parametrize("invalid", [0, -1, True, 1.5, "2", None], ids=["zero", "negative", "boolean", "fraction", "text", "missing"])
    def test_hold_before_launch_when_a_cpu_or_memory_request_is_invalid(self, estimated, field, invalid):
        entry = estimated.request["estimates"]["1"]
        if invalid is None:
            del entry[field]
        else:
            entry[field] = invalid
        expect_unstarted(estimated, 1)

    @pytest.mark.parametrize("estimates", [
        {"2": estimate()}, {"1": []}, [], {"1": estimate(slot="../orders")},
        {"1": estimate(slot="")}, {"1": estimate(slot=1)},
    ], ids=["missing task", "invalid record", "invalid map", "traversal", "empty", "numeric"])
    def test_hold_when_the_current_estimate_or_environment_name_is_invalid(self, estimated, estimates):
        estimated.request["estimates"] = estimates
        expect_unstarted(estimated, 1)

    @pytest.mark.parametrize("reading", ["", " mem_avail_mb=invalid", " mem_avail_mb=-1", " mem_avail_mb=2047"])
    def test_require_an_available_memory_reading_above_the_floor_before_using_an_estimate(self, estimated, reading):
        estimated.headroom(GO + reading)
        expect_unstarted(estimated, 1)

    def test_serialize_checks_sharing_an_environment_and_overlap_independent_checks(self, delivery):
        verify_overlap(delivery, estimate(slot="postgres"), estimate(slot="postgres"), estimate(slot="redis"))

    def test_capacity_admission_uses_live_memory_for_each_overlapping_command(self, estimated):
        estimated.request["estimates"] = {"1": estimate(memory_mib=1536), "2": estimate(memory_mib=1024)}
        marker = estimated.home / "running"
        gate = estimated.home / "release"
        with ThreadPoolExecutor(1) as pool, lease(estimated.home, "release"):
            job = pool.submit(estimated.heavy, 1, sys.executable, "-c", WAIT_FOR_RELEASE, str(gate), str(marker))
            wait_for_marker(marker=marker, job=job)
            estimated.headroom(f"{GO} mem_avail_mb=3071 min_mem_avail_mb=2048")
            expect_unstarted(estimated, 2)
            estimated.headroom(f"{GO} mem_avail_mb=3072 min_mem_avail_mb=2048")
            assert launch_probe(estimated, 2) == ("finished", True)
            assert not list((estimated.home / ".unix-utils-pytest-slots").glob("memory-*"))
        assert job.result() == {"status": "finished", "exit": 0}

    def test_capacity_admission_releases_all_slots_when_the_decision_lock_is_busy(self, estimated):
        directory = estimated.home / ".unix-utils-pytest-slots"
        estimated.request["estimates"]["1"] = estimate(cpu=3, slot="postgres")
        with ThreadPoolExecutor(1) as pool, lease(directory, "allocation"):
            contender = pool.submit(launch_probe, estimated, 1)
            completed, _ = wait([contender], timeout=4)
            assert completed == {contender}
            assert contender.result() == ("held", False)
            with lease(directory, 0), lease(directory, 1), lease(directory, 2):
                assert not (estimated.home / "worker-1").exists()
        assert launch_probe(estimated, 1) == ("finished", True)

    def test_capacity_admission_sleeps_with_bounded_jitter_outside_the_decision_lock(self, estimated, tmp_path):
        estimated.request.update(attempts=3, retry_seconds=0.2, timeout_seconds=15)
        low = f"{GO} mem_avail_mb=2048 min_mem_avail_mb=2048"
        estimated.headroom(low, low, f"{GO} mem_avail_mb=4096 min_mem_avail_mb=2048")
        startup = tmp_path / "sitecustomize.py"
        startup.write_text(startup.read_text() + """
import fcntl
import json
import random
import time

sleep = time.sleep
fractions = iter((0.25, 0.75))

def draw_delay(low, high):
    return low + (high - low) * next(fractions)

def observe_retry(seconds):
    if seconds < 0.1:
        return sleep(seconds)
    directory = Path.home() / ".unix-utils-pytest-slots"
    with (directory / "allocation").open("a") as decision:
        try:
            fcntl.flock(decision, fcntl.LOCK_EX | fcntl.LOCK_NB)
            free = True
        except BlockingIOError:
            free = False
        with (Path.home() / "retry").open("a") as log:
            print(json.dumps([seconds, free]), file=log)
    sleep(seconds)

random.uniform = draw_delay
time.sleep = observe_retry
""")
        assert launch_probe(estimated, 1) == ("finished", True)
        retry = estimated.home / "retry"
        assert retry.is_file()
        waits = [json.loads(line) for line in retry.read_text().splitlines()]
        assert [free for _, free in waits] == [True, True]
        durations = [seconds for seconds, _ in waits]
        assert all(0.1 <= seconds <= 0.2 for seconds in durations)
        assert durations[0] != durations[1]

    def test_capacity_admission_leaves_no_cpu_or_environment_locked_during_a_retry(self, estimated):
        directory = estimated.home / ".unix-utils-pytest-slots"
        estimated.request["estimates"]["1"] = estimate(cpu=3, slot="postgres")
        estimated.request.update(attempts=2, retry_seconds=0.1, timeout_seconds=15)
        estimated.env.update(PROBE_PYTHON=sys.executable, WAIT_AT_PROBE=WAIT_FOR_RELEASE)
        estimated.headroom(f"{GO} mem_avail_mb=2048 min_mem_avail_mb=2048", "waiting")
        with ThreadPoolExecutor(1) as pool, lease(estimated.home, "release"):
            job = pool.submit(launch_probe, estimated, 1)
            wait_for_marker(marker=estimated.home / "checking", job=job)
            with lease(directory, "allocation"), lease(estimated.repo / ".git", "heavy-postgres.lock"):
                with lease(directory, 0), lease(directory, 1), lease(directory, 2):
                    assert not (estimated.home / "worker-1").exists()
        assert job.result() == ("held", False)
        estimated.headroom(f"{GO} mem_avail_mb=4096 min_mem_avail_mb=2048")
        assert launch_probe(estimated, 1) == ("finished", True)

    def test_keep_all_requested_cpu_slots_until_the_child_exits(self, delivery):
        verify_overlap(delivery, estimate(cpu=2), estimate(cpu=2), estimate(cpu=1))

    def test_limit_parallel_pytest_to_the_estimated_worker_count_without_double_charging(self, estimated, parallel_runner):
        result = estimated.heavy(1, sys.executable, "-m", "pytest", "-q", "-n", "2", "configs/agents-cli/test_capacity.py", kind="xdist")
        assert_one_worker(estimated, result)

    @pytest.mark.parametrize("workers", ["2", "auto"])
    def test_run_the_checkouts_test_runner_under_the_resource_estimate_with_one_pytest_claim(
        self, estimated, parallel_runner, workers,
    ):
        result = estimated.heavy(1, "./configs/agents-cli/run-tests.py", "configs/agents-cli/test_capacity.py", "--", "-n", workers, kind="xdist")
        assert_one_worker(estimated, result)
        assert (estimated.home / "runner-checks").read_text() == "checked\n"

    @pytest.mark.parametrize(("quota", "placement", "ancestor"), [
        ("400000 100000", "0-10", "max 100000"),
        ("max 100000", "0-1,6-7", "max 100000"),
        ("800000 100000", "0-10", "200000 50000"),
        ("unreadable", "0-10", "max 100000"),
        ("max 100000", "broken", "max 100000"),
    ], ids=["quota", "placement", "ancestor quota", "invalid quota", "invalid placement"])
    def test_bound_the_cpu_worker_budget_by_linux_cgroup_quotas_and_cpu_placement(
        self, estimated, quota, placement, ancestor,
    ):
        estimated.env["FIXTURE_CPUS"] = "11"
        linux_capacity.linux_cpu_files(estimated.home.parent, quota=quota, placement=placement, ancestor=ancestor)
        assert occupy_other_sessions(estimated, 2) == ("held", False)


@pytest.mark.parametrize("change", ["scope", "authorization", "attempt"])
def test_recheck_the_recorded_assignment_after_revising_the_estimate(estimated, change):
    entry = estimated.request["estimates"]["1"]
    entry["memory_mib"] = 4097
    expect_unstarted(estimated, 1)
    entry["memory_mib"] = 512
    worker = estimated.workers[1]
    if change == "scope":
        worker["scope"] = estimated.request["tasks"]["1"] = {**worker["scope"], "writes": ["different.py"]}
    elif change == "authorization":
        estimated.request["authorized"] = False
    else:
        worker["attempt"] = 2
    expect_unstarted(estimated, 1)


@pytest.mark.parametrize(("kind", "runner", "args"), [
    ("cpu", "./configs/agents-cli/run-tests.py", ["--", "-n", "2"]),
    ("xdist", "./configs/agents-cli/run-tests.py", []),
    ("xdist", "./configs/agents-cli/run-tests.py", ["--", "-n", "0"]),
    ("xdist", "./configs/agents-cli/run-tests.py", ["--", "-n", "2", "-n", "0"]),
    ("xdist", "./configs/agents-cli/run-tests.py", ["-n", "2"]),
    ("xdist", "./other/run-tests.py", ["--", "-n", "2"]),
], ids=["wrong kind", "serial", "zero", "overridden", "missing separator", "lookalike"])
def test_refuse_to_start_a_misidentified_parallel_checkout_runner(estimated, parallel_runner, kind, runner, args):
    other = parallel_runner / "other"
    other.mkdir()
    executable(other / "run-tests.py", '#!/bin/sh\ntouch "$HOME/lookalike"\n')
    result = estimated.heavy(1, runner, "configs/agents-cli/test_capacity.py", *args, kind=kind)
    assert result["status"] == "held", result
    assert result["exit"] is None
    assert not (estimated.home / "runner-checks").exists()
    assert not (estimated.home / "lookalike").exists()


def test_run_a_named_environment_in_another_repository_during_an_active_check(estimated, tmp_path):
    root = tmp_path / "other-project"
    root.mkdir()
    other = Delivery(root, estimated.env)
    other.describe({1: [1]})
    other.request["active"] = other.start()["started"]
    other.request["estimates"] = {"1": estimate(slot="postgres")}
    estimated.request["estimates"]["1"] = estimate(slot="postgres")
    estimated.headroom(f"{GO} mem_avail_mb=4096 min_mem_avail_mb=2048")
    gate = estimated.home / "release"
    marker = estimated.home / "running"
    with ThreadPoolExecutor(1) as pool, lease(estimated.home, "release"):
        job = pool.submit(estimated.heavy, 1, sys.executable, "-c", WAIT_FOR_RELEASE, str(gate), str(marker))
        wait_for_marker(marker=marker, job=job)
        assert launch_probe(other, 1) == ("finished", True)
    assert job.result() == {"status": "finished", "exit": 0}


def test_share_cpu_slots_with_xdist_across_repositories_without_reserving_twice_for_a_test_worker(delivery):
    delivery.env["FIXTURE_CPUS"] = "3"
    delivery.tick()
    delivery.request["estimates"] = {"1": estimate(), "2": estimate()}
    delivery.headroom(f"{GO} mem_avail_mb=4096 min_mem_avail_mb=2048")
    other = repository(delivery.repo.parent / "invoices")
    shutil.copyfile(HARNESS_ROOT / "conftest.py", other / "conftest.py")
    (other / "scripts").mkdir()
    shutil.copyfile(HARNESS_ROOT / "scripts/git_ignored.py", other / "scripts/git_ignored.py")
    probe = other / "test_worker.py"
    probe.write_text(
        "import fcntl, pathlib, pytest\n"
        "def test_worker(worker_id):\n"
        "    assert worker_id == 'gw0'\n"
        "    home = pathlib.Path.home()\n"
        "    with (home / '.unix-utils-pytest-slots/0').open('a') as slot:\n"
        "        with pytest.raises(BlockingIOError):\n"
        "            fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
        "    (home / 'xdist-held').touch()\n"
    )
    reply = delivery.heavy(1, sys.executable, "-m", "pytest", "-q", "-n", "1", probe, kind="xdist")
    assert reply["status"] == "finished"
    assert reply["exit"] == 0
    assert (delivery.home / "xdist-held").is_file()
    assert launch_probe(delivery, 2) == ("finished", True)


def test_dispatch_only_selected_tasks_and_recover_each_active_checkout_from_a_new_coordinator(delivery):
    delivery.describe({1: [4, 2, 7], 2: [6, 8]})
    state = delivery.start({"PR-1": [4, 2], "PR-2": [6]})
    assert [entry["task"] for entry in state.get("started", [])] == [4, 2, 6], state
    assert state["status"] == "ok"
    assert_isolated(delivery.repo, state["started"])
    integrations = []
    for label, tasks in (("PR-1", [4, 2]), ("PR-2", [6])):
        record = state["prs"][label]
        assert record["active"] == tasks
        assert record["completed"] == record["pending"] == []
        integration = record["integration"]
        integrations.append(integration)
        assert integration["branch"] == delivery.request["prs"][label]["branch"]
        assert integration["destination"] == "origin/" + integration["branch"]
        assert git(integration["path"], "rev-parse", "HEAD") == delivery.request["tip"]
        for task in tasks:
            worker = delivery.workers[task]
            assert worker["pr"] == label
            assert worker["destination"] == integration["branch"]
            assert git(worker["path"], "rev-parse", "HEAD") == integration["tip"]
    assert_isolated(delivery.repo, integrations, helpers=0)
    assert sorted(map(len, reservations(delivery).values())) == [1, 1, 2, 2, 2]
    before = reservations(delivery)
    for action in ("status", "dispatch", "status"):
        restored = delivery.coordinate(action)
        assert restored["prs"] == state["prs"]
        assert restored["started"] == []
        assert reservations(delivery) == before


def test_create_the_integration_base_once_and_give_every_selected_task_the_same_parent_merge(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3, 4, 5]}, parents={3: [2, 1]})
    first = delivery.publish(2)
    second = delivery.publish(1)
    state = delivery.start({"PR-3": [3, 4]})
    assert [item["task"] for item in state.get("started", [])] == [3, 4], state
    assert set(state["prs"]) == {"PR-3"}
    integration = state["prs"]["PR-3"]["integration"]
    assert git(integration["path"], "show", "-s", "--format=%P") == f"{first} {second}"
    assert git(integration["path"], "rev-parse", "HEAD") == integration["tip"]
    for worker in state["started"]:
        assert git(worker["path"], "rev-parse", "HEAD") == integration["tip"]
        assert worker["parent_tips"] == {"feature-2": first, "feature-1": second}
    assert git(delivery.repo, "rev-parse", "feature-2") == first
    assert git(delivery.repo, "rev-parse", "feature-1") == second
    assert sorted(map(len, reservations(delivery).values())) == [1, 2, 2]


def test_serialize_racing_dispatches_and_keep_the_same_worker_and_helper_slots_on_retry(delivery):
    delivery.describe({1: [1]})
    delivery.write_plan()
    delivery.request["eligible"] = {"PR-1": [1]}

    def dispatch():
        return delivery.coordinate("dispatch")

    replies = race(dispatch, dispatch)
    assert sum(len(reply.get("started", [])) for reply in replies) == 1, replies
    worker, = [entry for reply in replies for entry in reply["started"]]
    assert worker["task"] == 1
    saved = delivery.coordinate("status")["prs"]["PR-1"]
    assert saved["active"] == [1]
    before = reservations(delivery)
    assert sorted(map(len, before.values())) == [1, 2]
    assert before[worker["item"]] == [worker["slot"], *worker["helpers"]]
    assert task_ids(dispatch()) == []
    assert reservations(delivery) == before
    assert delivery.coordinate("status")["prs"]["PR-1"] == saved


@pytest.mark.parametrize("field", ["writes", "callers", "outputs"])
def test_hold_new_work_when_a_running_workers_original_path_is_reassigned(delivery, field):
    state = delivery.start({"PR-1": [1]})
    assert task_ids(state) == [1]
    before = checkout_state(delivery)
    delivery.request["tasks"]["1"]["writes"] = ["replacement.py"]
    delivery.request["tasks"]["2"][field] = ["feature-1.py"]
    delivery.request["eligible"] = {"PR-2": [2]}
    reply = delivery.coordinate("dispatch")
    assert task_ids(reply) == []
    assert_held(reply, 2, "scope")
    assert delivery.coordinate("status")["prs"] == state["prs"]
    assert checkout_state(delivery) == before


@pytest.mark.parametrize("field", ["writes", "callers", "outputs"])
def test_hold_disjoint_dispatch_when_a_running_workers_declared_scope_changes(delivery, field):
    delivery.request["clients"] = 1
    assert task_ids(delivery.tick()) == [1]
    before = checkout_state(delivery)
    delivery.request["clients"] = 2
    delivery.request["tasks"]["1"][field] = ["replacement.py"]
    reply = delivery.tick()
    assert task_ids(reply) == []
    assert_held(reply, 2, "scope")
    assert checkout_state(delivery) == before


def test_hold_dispatch_when_the_running_task_disappears_from_the_snapshot(delivery):
    state = delivery.start({"PR-1": [1]})
    assert task_ids(state) == [1]
    before = checkout_state(delivery)
    del delivery.request["tasks"]["1"]
    delivery.request["eligible"] = {"PR-2": [2]}
    reply = delivery.coordinate("dispatch")
    assert task_ids(reply) == []
    assert_held(reply, 2, "scope")
    assert delivery.coordinate("status")["prs"] == state["prs"]
    assert checkout_state(delivery) == before


def test_hold_heavy_work_when_another_running_workers_scope_changes(delivery):
    assert task_ids(delivery.tick()) == [1, 2]
    before = checkout_state(delivery)
    delivery.request["tasks"]["1"]["writes"] = ["replacement.py"]
    assert launch_probe(delivery, 2) == ("held", False)
    assert checkout_state(delivery) == before


def run_lifecycle(delivery, action, item, *args):
    result = subprocess.run(
        [sys.executable, LIFECYCLE, action, "--run", delivery.request["run"], "--item", item, *args],
        cwd=delivery.repo, env=delivery.env, text=True, capture_output=True, check=True, timeout=30,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize("helpers", [
    pytest.param(2, id="Count detached verification, metrics, probe and stack checkouts against the same limit without falling back to the main checkout"),
])
def test_count_detached_verification_and_stack_helpers_before_starting_the_child(delivery, helpers):
    delivery.describe({1: [1], 2: [2]}, parents={2: [1]})
    delivery.publish(1)
    delivery.request["tasks"]["2"]["helpers"] = helpers
    occupy_worktrees(delivery, 58)
    for item in ("verification", "metrics", "probe"):
        slot, = run_lifecycle(delivery, "reserve", item, "--helpers", "0")["slots"]
        helper = run_lifecycle(delivery, "create", item, "--slot", slot, "--detach", "--base", delivery.request["tip"])
        assert git(helper["path"], "branch", "--show-current") == ""
    (delivery.repo / "invoice").write_text("local edits")
    git(delivery.repo, "add", "invoice")
    before = checkout_state(delivery)
    index = (delivery.repo / ".git/index").read_bytes()

    reply = delivery.start({"PR-2": [2]})

    assert_held(reply, 2, "worktree")
    assert task_ids(reply) == []
    assert checkout_state(delivery) == before
    assert (delivery.repo / ".git/index").read_bytes() == index
    assert (delivery.repo / "invoice").read_text() == "local edits"
    assert delivery.coordinate("status")["prs"] == {}


def interrupted_child_before_second_parent_merge(delivery):
    first = delivery.publish(2)
    delivery.publish(1)
    reservation = run_lifecycle(delivery, "reserve", "PR-3-task-3", "--helpers", "1", "--integration", "PR-3")
    child = run_lifecycle(
        delivery, "create", "PR-3", "--slot", reservation["integration"][0], "--branch", "feature-3",
        "--base", first, "--kind", "pr", "--destination", "origin/feature-3",
    )
    return Path(child["path"])


def interrupted_child_with_ignored_draft(delivery):
    path = interrupted_child_before_second_parent_merge(delivery)
    with (delivery.repo / ".git/info/exclude").open("a") as exclude:
        exclude.write("\nfeature-1.py\n")
    return write_hidden_draft(path)


def test_preserve_an_ignored_draft_on_retry_before_merging_the_second_parent(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={3: [2, 1]})
    draft = interrupted_child_with_ignored_draft(delivery)
    path = draft.parent
    original = draft.read_bytes()
    refs = git(path, "show-ref", "--head")
    assert delivery.coordinate("status")["prs"] == {}

    reply = delivery.start({"PR-3": [3]})

    assert draft.read_bytes() == original
    assert git(path, "show-ref", "--head") == refs
    assert reply.get("started") == [], reply
    assert delivery.coordinate("status")["prs"] == {}


def test_hold_only_the_interrupted_child_with_an_ignored_draft_and_start_independent_work(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3], 4: [4]}, parents={3: [2, 1]})
    draft = interrupted_child_with_ignored_draft(delivery)
    original = draft.read_bytes()
    refs = git(draft.parent, "rev-parse", "HEAD", "refs/heads/feature-3")

    reply = delivery.start({"PR-3": [3], "PR-4": [4]})

    assert draft.read_bytes() == original
    assert git(draft.parent, "rev-parse", "HEAD", "refs/heads/feature-3") == refs
    assert task_ids(reply) == [4], reply
    assert_held(reply, 3, draft.name)
    assert set(delivery.coordinate("status")["prs"]) == {"PR-4"}


def test_hold_only_the_interrupted_child_with_a_deleted_tracked_first_parent_file_and_start_independent_work(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3], 4: [4]}, parents={3: [2, 1]})
    path = interrupted_child_before_second_parent_merge(delivery)
    deleted = path / "feature-2.py"
    deleted.unlink()
    refs = git(path, "rev-parse", "HEAD", "refs/heads/feature-3")

    reply = delivery.start({"PR-3": [3], "PR-4": [4]})

    assert git(path, "diff", "--name-status") == f"D\t{deleted.name}"
    assert git(path, "diff", "--cached", "--name-only") == ""
    assert git(path, "rev-parse", "HEAD", "refs/heads/feature-3") == refs
    assert task_ids(reply) == [4], reply
    assert_held(reply, 3, deleted.name)
    assert set(delivery.coordinate("status")["prs"]) == {"PR-4"}


def test_queue_both_pull_requests_without_reserving_any_checkout_when_the_first_helper_cannot_fit(delivery):
    occupied = occupy_worktrees(delivery, 62)
    before = checkout_state(delivery)
    assert reservations(delivery) == {"reports": occupied}
    delivery.write_plan()
    delivery.request["eligible"] = {"PR-1": [1], "PR-2": [2]}
    for _ in range(2):
        reply = delivery.coordinate("dispatch")
        assert_held(reply, 1, "worktree")
        assert_held(reply, 2, "worktree")
        assert task_ids(reply) == []
        assert_hold(reply, "worktree")
        assert delivery.coordinate("status")["prs"] == {}
        assert checkout_state(delivery) == before
        assert git(delivery.repo, "branch", "--list", "tasks/*") == ""


def assert_complete_group(delivery, reply, occupied):
    worker, = reply["started"]
    assert set(reply["prs"]) == {worker["pr"]}
    integration = reply["prs"][worker["pr"]]["integration"]
    assert_isolated(delivery.repo, [integration], helpers=0)
    assert_isolated(delivery.repo, [worker])
    assert reservations(delivery) == {
        "reports": occupied,
        integration["item"]: [integration["slot"]],
        worker["item"]: [worker["slot"], *worker["helpers"]],
    }


def test_start_only_the_first_pull_request_once_when_just_its_task_and_helper_fit(delivery):
    occupied = occupy_worktrees(delivery, 61)
    reply = delivery.start()
    assert task_ids(reply) == [1]
    assert_held(reply, 2, "worktree")
    assert_complete_group(delivery, reply, occupied)
    before = checkout_state(delivery)
    retry = delivery.coordinate("dispatch")
    assert task_ids(retry) == []
    assert_held(retry, 2, "worktree")
    assert retry["prs"] == reply["prs"]
    assert checkout_state(delivery) == before


def test_grant_the_last_three_worktree_slots_to_one_complete_pull_request_across_racing_runs(delivery):
    occupied = occupy_worktrees(delivery, 61)
    delivery.write_plan()

    delivery.request["eligible"] = {"PR-1": [1]}
    invoices = copy(delivery)
    invoices.request = {**delivery.request, "run": "invoices", "eligible": {"PR-2": [2]}}
    replies = race(lambda: delivery.coordinate("dispatch"), lambda: invoices.coordinate("dispatch"))
    assert sum(len(reply["started"]) for reply in replies) == 1, replies
    loser, = [reply for reply in replies if not reply["started"]]
    assert_hold(loser, "worktree")
    assert loser["prs"] == {}
    winner, = [reply for reply in replies if reply["started"]]
    assert_complete_group(delivery, winner, occupied)


def test_preserve_a_foreign_branch_when_a_task_checkout_fails_after_reservation(delivery):
    git(delivery.repo, "branch", "tasks/payments/PR-1-task-1")
    foreign = delivery.repo.parent / "foreign"
    git(delivery.repo, "worktree", "add", "-q", str(foreign), "tasks/payments/PR-1-task-1")
    (foreign / "invoice").write_bytes(b"external changes")
    git(foreign, "add", "invoice")
    reply = delivery.start()
    assert [worker["task"] for worker in reply.get("started", [])] == [2], reply
    assert reply["status"] == "ok"
    assert_held(reply, 1, "branch")
    before = reservations(delivery)
    assert len(before[delivery.workers[2]["item"]]) == 2
    assert task_ids(delivery.coordinate("dispatch")) == []
    assert reservations(delivery) == before
    assert git(foreign, "show", ":invoice") == "external changes"
    assert (foreign / "invoice").read_bytes() == b"external changes"
    assert git(foreign, "rev-parse", "HEAD") == delivery.request["tip"]


@pytest.mark.parametrize("invalid", ["unauthorized", "wrong-pr", "missing", "stale-parent", "capacity"])
def test_verify_authorized_tasks_and_their_parents_before_creating_any_worktree(delivery, invalid):
    delivery.describe({1: [1], 2: [2, 3]}, parents={2: [1]})
    delivery.publish(1)
    delivery.write_plan()
    delivery.request["eligible"] = {"PR-2": [3]}
    if invalid == "unauthorized":
        delivery.request["authorized"] = False
    elif invalid == "wrong-pr":
        delivery.request["eligible"]["PR-2"] = [3, 1]
    elif invalid == "missing":
        delivery.request.pop("eligible")
    elif invalid == "stale-parent":
        git(delivery.repo, "update-ref", "refs/remotes/origin/feature-1", "main")
    else:
        delivery.headroom(NO_GO)
    reply = delivery.coordinate("dispatch")
    reasons = {
        "unauthorized": "author", "wrong-pr": "eligible", "missing": "eligible",
        "stale-parent": "parent", "capacity": "headroom",
    }
    assert reasons[invalid] in reply.get("reason", "").lower(), reply
    assert_hold(reply, reasons[invalid])
    assert reply["reason"]
    assert git(delivery.repo, "branch", "--list", "feature-2") == ""
    assert not (delivery.repo / ".git/worktree-capacity.json").exists()


def test_keep_each_pull_requests_state_separate_when_the_coordinator_records_simultaneous_results(delivery):
    delivery.start()
    results = race(lambda: delivery.finish(1), lambda: delivery.finish(2, pr="PR-2"))
    assert [result["status"] for result in results] == ["ok", "ok"], results
    snapshot = delivery.coordinate("status")["prs"]
    for label, task in (("PR-1", 1), ("PR-2", 2)):
        assert snapshot[label]["pending"] == [task]
        assert snapshot[label]["active"] == []
    delivery.integrate(delivery.prepare(2, pr="PR-2"))
    state = delivery.coordinate("status")["prs"]
    assert state["PR-1"] == snapshot["PR-1"]
    assert state["PR-2"]["completed"] == [2]


def test_record_each_queue_change_once_after_duplicate_completion_notices(delivery):
    delivery.describe({1: [1, 2, 3]}, needs={3: [1]})
    delivery.start()
    delivery.finish(2)
    notice = {"pr": "PR-1", "task": 2, "tip": git(delivery.workers[2]["path"], "rev-parse", "HEAD")}
    replay = delivery.coordinate("finish", **notice)
    assert replay["prs"]["PR-1"]["pending"] == [2], replay
    assert_hold(delivery.coordinate("prepare", pr="PR-1", task=2), "order")
    first = delivery.complete(1)
    dispatched = delivery.coordinate("dispatch")
    assert task_ids(dispatched) == [3], dispatched
    successor, = dispatched["started"]
    assert git(successor["path"], "rev-parse", "HEAD") == first["tip"]
    assert git(successor["path"], "show", "HEAD:feature-1.py") == "amount = 1"
    before = reservations(delivery)
    delivery.coordinate("finish", **notice)
    assert task_ids(delivery.coordinate("dispatch")) == []
    assert reservations(delivery) == before
    delivery.integrate(delivery.prepare(2))
    delivery.coordinate("finish", **notice)
    state = delivery.coordinate("status")["prs"]["PR-1"]
    assert state["completed"] == [1, 2]
    assert state["pending"] == []
    assert state["active"] == [3]


def test_an_interrupted_checkpoint_preserves_the_previous_queue_for_a_replayed_notice(delivery):
    delivery.describe({1: [1]})
    previous = delivery.start()["prs"]["PR-1"]
    interrupt_checkpoint_write(delivery=delivery, action=lambda: delivery.finish(1))
    assert delivery.coordinate("status")["prs"]["PR-1"] == previous
    tip = git(delivery.workers[1]["path"], "rev-parse", "HEAD")
    replay = delivery.coordinate("finish", pr="PR-1", task=1, tip=tip)
    assert replay["prs"]["PR-1"]["pending"] == [1]
    assert replay["prs"]["PR-1"]["active"] == []


@pytest.mark.parametrize("dirty", [False, True])
def test_preserve_another_contributors_staged_changes_during_parallel_work(delivery, dirty):
    feature = delivery.repo / "feature-1.py"
    if dirty:
        feature.write_bytes(b"staged\n")
        git(delivery.repo, "add", feature.name)
        feature.write_bytes(b"other edits\n")
    index = delivery.repo / ".git/index"
    before = index.read_bytes()
    delivery.start()
    delivery.complete(1)
    assert index.read_bytes() == before
    assert git(delivery.repo, "branch", "--show-current") == "main"
    assert git(delivery.repo, "rev-parse", "main") == delivery.request["tip"]
    assert feature.exists() == dirty
    if dirty:
        assert feature.read_bytes() == b"other edits\n"
        assert git(delivery.repo, "show", ":feature-1.py") == "staged"


def test_merge_a_batch_of_task_results_only_into_its_own_pull_request(delivery):
    delivery.describe({1: [4, 2, 7], 2: [6, 8]})
    state = delivery.start({"PR-1": [4, 2], "PR-2": [6]})
    assert task_ids(state) == [4, 2, 6]
    left = state["prs"]["PR-1"]["integration"]
    right = state["prs"]["PR-2"]["integration"]
    assert_isolated(delivery.repo, [left, right], helpers=0)
    assert_isolated(delivery.repo, list(state["started"]))
    assert {left["path"], right["path"]}.isdisjoint(worker["path"] for worker in state["started"])
    for receipt in [left, right]:
        assert receipt["destination"] == "origin/" + receipt["branch"]
        assert receipt["helpers"] == []
    delivery.finish(2)
    delivery.complete(4)
    second = delivery.prepare(2)
    delivery.integrate(second)
    assert git(left["path"], "ls-files").splitlines() == ["feature-2.py", "feature-4.py"]
    assert git(right["path"], "rev-parse", "HEAD") == delivery.request["tip"]
    assert git(delivery.workers[6]["path"], "ls-files") == ""
    assert task_ids(delivery.coordinate("dispatch")) == []
    assert sorted(map(len, reservations(delivery).values())) == [1, 1, 2, 2, 2]



def test_rebase_the_second_disjoint_sibling_onto_the_first_before_checks_and_pass_and_fast_forward_only_to_the_reviewed_commit(delivery):
    integration = child_delivery(delivery)
    for worker in delivery.workers.values():
        assert git(worker["path"], "rev-parse", "HEAD") == integration["tip"]
    delivery.finish(4, pr="PR-3")
    second = delivery.workers[4]["path"]
    old = git(second, "rev-parse", "HEAD")
    first = delivery.complete(3, pr="PR-3")
    candidate = delivery.prepare(4, pr="PR-3")
    assert candidate["base_tip"] == first["tip"]
    assert git(second, "rev-parse", "HEAD^") == first["tip"]
    assert git(second, "rev-parse", "HEAD") == candidate["tip"] != old
    assert git(second, "show", "HEAD:feature-4.py") == "amount = 4"
    assert git(integration["path"], "rev-parse", "HEAD") == first["tip"]
    for changes in ({"checks": old}, {"review": {**approval(candidate)["review"], "tip": old}},
                    {"checks": "failed"}, {"approved": False}):
        denied = delivery.coordinate("integrate", **{**approval(candidate), **changes})
        assert_hold(denied, "")
        assert git(integration["path"], "rev-parse", "HEAD") == first["tip"]
    delivery.integrate(candidate)
    assert git(integration["path"], "rev-parse", "HEAD") == candidate["tip"]
    assert git(integration["path"], "ls-files").splitlines() == [
        "feature-1.py", "feature-2.py", "feature-3.py", "feature-4.py",
    ]


@pytest.mark.parametrize("change", [
    "previous_tip", "base_tip", "tip", "approved", "verified", "unauthorized", "scope", "dirty",
    "unfinished rebase", "other branch", "moved integration", "unrelated history", "paused",
])
def test_hold_reconciliation_and_preserve_both_checkouts_without_an_exact_verified_rebase(*, delivery, interrupted_rebase, change):
    event = interrupted_rebase.copy()
    worker = Path(delivery.workers[2]["path"])
    if change in ("previous_tip", "base_tip", "tip"):
        event[change] = delivery.request["tip"]
    elif change in ("approved", "verified"):
        event[change] = False
    elif change == "unauthorized":
        delivery.request["authorized"] = False
    elif change == "scope":
        delivery.request["tasks"]["2"]["writes"] = ["other.py"]
    elif change == "dirty":
        (worker / "feature-2.py").write_text("amount = 42\n")
        git(worker, "add", "feature-2.py")
    elif change == "unfinished rebase":
        Path(git(worker, "rev-parse", "--path-format=absolute", "--git-path", "rebase-merge")).mkdir()
    elif change == "other branch":
        git(worker, "switch", "-qc", "foreign")
    elif change == "moved integration":
        integration = delivery.coordinate("status")["prs"]["PR-1"]["integration"]
        git(integration["path"], "commit", "--allow-empty", "-qm", "Advance integration")
    elif change == "unrelated history":
        git(worker, "rebase", "--onto", "main", event["base_tip"])
        git(worker, "commit", "--allow-empty", "-qm", "Change outside the current integration history")
        event["tip"] = git(worker, "rev-parse", "HEAD")
        assert event["tip"] != event["previous_tip"]
    elif change == "paused":
        assert_hold(delivery.coordinate("pause", pr="PR-1"), "paus")
    before = checkout_state(delivery)
    records = delivery.coordinate("status")["prs"]
    assert_hold(delivery.coordinate("reconcile_task", **event), "")
    assert delivery.coordinate("status")["prs"] == records
    assert checkout_state(delivery) == before
    if change == "dirty":
        assert git(worker, "show", ":feature-2.py") == "amount = 42"


@pytest.mark.parametrize("state", ["active", "waiting for first task"])
def test_reconcile_only_stopped_tasks_that_are_next_in_plan_order(*, delivery, state):
    delivery.describe({1: [1, 2]})
    record = delivery.start()["prs"]["PR-1"]
    task = 1 if state == "active" else 2
    if state == "waiting for first task":
        record = delivery.finish(task)["prs"]["PR-1"]
    worker = record["workers"][str(task)]
    git(worker["path"], "commit", "--allow-empty", "-qm", "Unrecorded change")
    tip = git(worker["path"], "rev-parse", "HEAD")
    held = delivery.coordinate(
        "reconcile_task", pr="PR-1", task=task, previous_tip=worker["tip"], base_tip=record["integration"]["tip"],
        tip=tip, approved=True, verified=True,
    )
    assert_hold(held, "")
    assert delivery.coordinate("status")["prs"]["PR-1"] == record
    assert git(worker["path"], "rev-parse", "HEAD") == tip


def test_recover_a_rebased_sibling_after_interruption_and_integrate_once_after_fresh_checks_and_review(*, delivery, interrupted_rebase, pending_sibling):
    event = interrupted_rebase
    candidate = {key: event[key] for key in ("pr", "task", "base_tip", "tip")}
    integration = pending_sibling["integration"]["path"]
    before = checkout_state(delivery)
    assert_hold(delivery.coordinate("prepare", pr="PR-1", task=2), "")
    assert_hold(delivery.coordinate("integrate", **approval(candidate)), "")
    assert delivery.coordinate("status")["prs"]["PR-1"] == pending_sibling
    reply = delivery.coordinate("reconcile_task", **event)
    assert reply["status"] == "ok", reply
    workers = pending_sibling["workers"]
    updated = {**workers, "2": {**workers["2"], "tip": event["tip"]}}
    assert reply["prs"]["PR-1"] == {**pending_sibling, "workers": updated}
    assert task_ids(reply) == []
    assert checkout_state(delivery) == before
    assert_hold(delivery.coordinate("integrate", **approval(candidate)), "")
    assert delivery.prepare(2) == candidate
    stale = approval({**candidate, "tip": event["previous_tip"]})
    for field in ("checks", "review", "approved"):
        value = False if field == "approved" else stale[field]
        assert_hold(delivery.coordinate("integrate", **{**approval(candidate), field: value}), "")
        assert git(integration, "rev-parse", "HEAD") == event["base_tip"]
    accepted = delivery.integrate(candidate)["prs"]["PR-1"]
    assert accepted["completed"] == [1, 2]
    assert accepted["pending"] == []
    assert accepted["accepted"] == candidate
    assert_hold(delivery.coordinate("integrate", **approval(candidate)), "")
    assert git(integration, "rev-parse", "HEAD") == event["tip"]


def test_reconciliation_discards_a_prepared_candidate_when_the_stopped_task_changes(*, delivery, pending_sibling):
    obsolete = delivery.prepare(2)
    worker = delivery.workers[2]["path"]
    Path(worker, "feature-2.py").write_text("amount = 22\n")
    git(worker, "commit", "-qam", "Correct the reviewed series")
    changed = {**obsolete, "tip": git(worker, "rev-parse", "HEAD")}
    assert_hold(delivery.coordinate("prepare", pr="PR-1", task=2), "")
    assert_hold(delivery.coordinate("integrate", **approval(obsolete)), "")
    reply = delivery.coordinate("reconcile_task", **changed, previous_tip=obsolete["tip"], approved=True, verified=True)
    assert reply["status"] == "ok", reply
    record = reply["prs"]["PR-1"]
    assert record["candidate"] is None
    assert record["workers"]["2"]["finished_tip"] == pending_sibling["workers"]["2"]["finished_tip"]
    assert record["workers"]["2"]["tip"] == changed["tip"]
    assert_hold(delivery.coordinate("integrate", **approval(changed)), "")
    assert delivery.prepare(2) == changed
    assert_hold(delivery.coordinate("integrate", **approval(obsolete)), "")
    assert delivery.integrate(changed)["prs"]["PR-1"]["completed"] == [1, 2]
