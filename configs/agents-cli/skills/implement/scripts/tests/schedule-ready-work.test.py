import fcntl
import importlib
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
import implement_cli_support as support

sys.path.insert(0, str(support.SCRIPTS_DIR.parents[2] / "scripts/tests"))
sys.path.insert(0, str(support.SCRIPTS_DIR.parents[2] / "scripts"))
sys.path.insert(0, str(support.SCRIPTS_DIR.parents[2] / "lib"))
from checkout.reserved_checkout import LIFECYCLE

linux_capacity = importlib.import_module("linux_capacity")

SCHEDULER = support.SCRIPTS_DIR / "schedule-ready-work.py"
ROOT = SCHEDULER.parents[5]
GO = "HEADROOM=GO"
NO_GO = "HEADROOM=NO-GO"
UNKNOWN = "HEADROOM=UNKNOWN"
FAKE_MACHINE = """#!/bin/sh
case "$*" in
    *check-machine-headroom.py*) ;;
    *) exit 127 ;;
esac
echo check >> "$HOME/probes"
read -r result < "$HOME/readings"
if [ "$(wc -l < "$HOME/readings")" -gt 1 ]; then
    sed '1d' "$HOME/readings" > "$HOME/next"
    mv "$HOME/next" "$HOME/readings"
fi
case "$result" in
    waiting)
        "$PROBE_PYTHON" -c "$WAIT_AT_PROBE" "$HOME/release" "$HOME/checking" || exit 3
        echo HEADROOM=GO ;;
    stalled) exec sleep 2 ;;
    failed) echo HEADROOM=GO; exit 3 ;;
    HEADROOM=NO-GO*) echo "$result"; exit 1 ;;
    HEADROOM=UNKNOWN*) echo "$result"; exit 2 ;;
    *) echo "$result" ;;
esac
"""
CPU_COUNTS = """
import os
cores = int(os.environ["FIXTURE_CPUS"])
os.cpu_count = lambda: cores
if hasattr(os, "process_cpu_count"):
    os.process_cpu_count = lambda: cores
if hasattr(os, "sched_getaffinity"):
    os.sched_getaffinity = lambda pid: set(range(cores))
"""


def executable(path, body):
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


def git(repo, *args):
    repo = Path(repo)
    return subprocess.check_output(
        ["git", "-C", repo, *args], text=True, env=support.isolated_env(repo.parent), timeout=10,
    ).strip()


def repository(path):
    path.mkdir()
    git(path, "init", "-q", "--template=", "-b", "main")
    git(path, "config", "user.name", "Alice")
    git(path, "config", "user.email", "alice@example.org")
    git(path, "commit", "--allow-empty", "-qm", "initial")
    git(path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return path.resolve()


def task_ids(reply):
    return [entry["task"] for entry in reply["started"]]


def assert_held(reply, task, reason):
    reasons = {entry["task"]: entry["reason"] for entry in reply["held"]}
    assert task in reasons, reply
    assert reason in reasons[task].lower(), reasons


def assert_isolated(repo, workers, *, helpers=1):
    paths = [Path(worker["path"]) for worker in workers]
    assert all(path.parent == repo / ".worktrees" for path in paths)
    assert len(set(paths)) == len(workers)
    indexes = [git(path, "rev-parse", "--path-format=absolute", "--git-path", "index") for path in [repo, *paths]]
    assert len(set(indexes)) == len(indexes)
    records = json.loads((repo / ".git/worktree-capacity.json").read_text())
    for worker in workers:
        reservation, = [record for record in records if record["item"] == worker["item"]]
        assert reservation["run"] == worker["run"]
        assert reservation["slots"] == [worker["slot"], *worker["helpers"]]
        assert len(worker["helpers"]) == helpers
        assert git(worker["path"], "branch", "--show-current") == worker["branch"]


class Delivery:
    def __init__(self, root, env):
        self.repo = repository(root / "project")
        self.env = env
        self.plan = root / "plan_payments.md"
        self.groups = {1: [1], 2: [2]}
        self.parents = {}
        self.needs = {}
        self.done = []
        self.workers = {}
        self.request = {
            "plan": str(self.plan), "run": "payments", "mode": "merge", "clients": 6,
            "authorized": True, "base": "main", "tip": git(self.repo, "rev-parse", "HEAD"),
            "prs": {}, "tasks": {}, "active": [], "gates": {}, "attempts": 1,
            "retry_seconds": 0.01, "timeout_seconds": 0.3,
        }
        self.headroom(GO)

    @property
    def home(self):
        return Path(self.env["HOME"])

    def headroom(self, *results):
        (self.home / "readings").write_text("\n".join(results) + "\n")

    def observations(self):
        return (self.home / "probes").read_text().splitlines()

    def describe(self, groups, *, parents=None, needs=None):
        self.groups = groups
        self.parents = parents or {}
        self.needs = needs or {}
        self.request["prs"] = {
            f"PR-{pr}": {"owner": f"owner-{pr}", "branch": f"feature-{pr}", "status": "pending"}
            for pr in groups
        }
        self.request["tasks"] = {
            str(task): {"writes": [f"feature-{task}.py"], "callers": [], "outputs": [], "helpers": 1}
            for tasks in groups.values() for task in tasks
        }

    def task_lines(self, task):
        status = "[Done] " if task in self.done else ""
        lines = [f"### {task}. {status}Update feature {task}", ""]
        if task in self.needs:
            lines.append("**Depends on**:")
            lines.extend(f"- Task {parent}" for parent in self.needs[task])
        else:
            lines.append("**Depends on**: none")
        lines.append("")
        return lines

    def write_plan(self):
        lines = ["## Task Breakdown", ""]
        for tasks in self.groups.values():
            for task in tasks:
                lines.extend(self.task_lines(task))
        lines.extend(["## PR Breakdown", ""])
        if self.request["mode"] != "auto":
            lines.extend(["Mode: " + self.request["mode"], ""])
        for pr, tasks in self.groups.items():
            record = self.request["prs"][f"PR-{pr}"]
            labels = [f"PR-{parent}" for parent in self.parents.get(pr, [])]
            dependencies = ", ".join(labels) or "none"
            numbers = ", ".join(map(str, tasks))
            branch = f" Branch: `{record['branch']}`." if record["status"] == "open" else ""
            lines.append(f"{pr}. **PR-{pr}** - Payments. Tasks: {numbers}. Depends on: {dependencies}.{branch}")
        self.plan.write_text("\n".join(lines) + "\n")

    def publish(self, pr):
        record = self.request["prs"][f"PR-{pr}"]
        parents = self.parents.get(pr, [])
        base = self.request["prs"][f"PR-{parents[0]}"]["branch"] if parents else "main"
        branch = record["branch"]
        git(self.repo, "switch", "-qc", branch, base)
        for task in self.groups[pr]:
            path = f"feature-{task}.py"
            (self.repo / path).write_text(f"amount = {task}\n")
            git(self.repo, "add", path)
        git(self.repo, "commit", "-qm", branch)
        tip = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "update-ref", f"refs/remotes/origin/{branch}", tip)
        git(self.repo, "switch", "-q", "main")
        record.update(status="open", tip=tip, draft_base=base, verified=True)
        self.done.extend(self.groups[pr])
        self.request["active"] = [worker for worker in self.request["active"] if worker["pr"] != f"PR-{pr}"]
        return tip

    def invoke(self, *args, event=None):
        request = self.request if event is None else {**self.request, "event": event}
        response = subprocess.run(
            [sys.executable, SCHEDULER, *args], cwd=self.repo, env=self.env,
            input=json.dumps(request), text=True, capture_output=True, timeout=30,
        )
        assert response.returncode == 0, response.stderr
        return json.loads(response.stdout)

    def tick(self):
        self.write_plan()
        reply = self.invoke("tick")
        self.request["active"].extend(reply["started"])
        return reply

    def heavy(self, task, *command, kind="cpu"):
        return self.invoke("heavy", str(task), kind, "--", *command)

    def coordinate(self, action, **fields):
        return self.invoke("coordinate", event={"action": action, **fields})

    def start(self, eligible=None):
        self.request["eligible"] = eligible if eligible is not None else {
            f"PR-{pr}": tasks for pr, tasks in self.groups.items()
            if self.request["prs"][f"PR-{pr}"]["status"] == "pending"
        }
        for number, task in self.request["tasks"].items():
            task["writes"] = [f"feature-{number}.py"]
        self.write_plan()
        reply = self.coordinate("dispatch")
        self.workers.update({entry["task"]: entry for entry in reply.get("started", [])})
        return reply

    def finish(self, task, *, pr="PR-1"):
        worker = self.workers[task]
        path = Path(worker["path"])
        feature = f"feature-{task}.py"
        (path / feature).write_text(f"amount = {task}\n")
        git(path, "add", feature)
        git(path, "commit", "-qm", feature)
        return self.coordinate("finish", pr=pr, task=task, tip=git(path, "rev-parse", "HEAD"))

    def prepare(self, task, *, pr="PR-1"):
        result = self.coordinate("prepare", pr=pr, task=task)
        assert result["status"] == "ok", result
        return result["candidate"]

    def integrate(self, candidate, **changes):
        reply = self.coordinate("integrate", **approval(candidate), **changes)
        assert reply["status"] == "ok", reply
        return reply

    def complete(self, task, *, pr="PR-1"):
        result = self.finish(task, pr=pr)
        assert result["status"] == "ok", result
        candidate = self.prepare(task, pr=pr)
        self.integrate(candidate)
        return candidate


@pytest.fixture
def delivery(tmp_path):
    env = support.isolated_env(tmp_path)
    env.update(PATH=f"{tmp_path}:{env['PATH']}", PYTHONPATH=str(tmp_path), FIXTURE_CPUS="5")
    env["FIXTURE_LINUX"] = str(tmp_path)
    (tmp_path / "sitecustomize.py").write_text(CPU_COUNTS + linux_capacity.LINUX_FILE_READS)
    launcher = tmp_path / "uv"
    executable(launcher, FAKE_MACHINE)
    preflight = subprocess.run([launcher, "--version"], env=env, timeout=10)
    assert preflight.returncode == 127
    assert not (Path(env["HOME"]) / "probes").exists()
    executable(tmp_path / "gh", '#!/bin/sh\nexit 1\n')
    run = Delivery(tmp_path, env)
    run.describe({1: [1], 2: [2]})
    return run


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


def launch_probe(delivery, task):
    marker = delivery.home / f"worker-{task}"
    result = delivery.heavy(task, sys.executable, "-c", "import sys, pathlib; pathlib.Path(sys.argv[1]).touch()", str(marker))
    return result["status"], marker.exists()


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


def test_allow_four_cpu_workers_on_five_logical_cpus_only_when_bruno_explicitly_says_he_is_away(delivery):
    delivery.tick()
    assert occupy_other_sessions(delivery, 3) == ("held", False)
    delivery.env["UNIX_UTILS_AWAY"] = "1"
    assert occupy_other_sessions(delivery, 3) == ("finished", True)
    (delivery.home / "worker-1").unlink()
    assert occupy_other_sessions(delivery, 4) == ("held", False)


@pytest.mark.parametrize("away", ["0", "1"])
def test_allow_one_cpu_worker_on_a_single_logical_cpu_in_either_mode(delivery, away):
    delivery.env.update(FIXTURE_CPUS="1", UNIX_UTILS_AWAY=away)
    delivery.tick()
    assert occupy_other_sessions(delivery, 1) == ("held", False)
    assert launch_probe(delivery, 1) == ("finished", True)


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
    delivery.env["FIXTURE_CPUS"] = "1"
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
    delivery.env["FIXTURE_CPUS"] = "1"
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
    for relative in (
        "conftest.py", "run-tests.py", "configs/agents-cli/scripts/git_ignored.py",
        "configs/agents-cli/lib/machine/machine_capacity.py",
    ):
        destination = checkout / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, destination)
    executable(checkout / "configs/agents-cli/scripts/check-machine-headroom.py",
               '#!/bin/sh\necho checked >> "$HOME/runner-checks"\necho HEADROOM=GO\n')
    (checkout / "test_capacity.py").write_text(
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
    @pytest.mark.parametrize("command", [
        (sys.executable, "-m", "pytest"), ("./run-tests.py",),
    ], ids=["direct pytest", "checkout runner"])
    def test_hold_cpu_work_when_project_defaults_can_enable_parallel_pytest(self, estimated, parallel_runner, command):
        (parallel_runner / "pytest.ini").write_text("[pytest]\naddopts = -n auto\n")
        suite = parallel_runner / "test_serial.py"
        suite.write_text(
            "from pathlib import Path\n"
            "def test_serial(worker_id):\n"
            "    (Path.home() / 'worker').write_text(worker_id)\n"
        )
        marker = estimated.home / "worker"
        serial = (suite.name, "--", "-n0") if command == ("./run-tests.py",) else ("-n0", suite.name)
        result = estimated.heavy(1, *command, *serial)
        assert result == {"status": "finished", "exit": 0}, result
        assert marker.read_text() == "master"
        marker.unlink()
        result = estimated.heavy(1, *command, suite.name)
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
    pytest.param(estimate(memory_mib=2048), id="memory"),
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

    def test_share_requested_memory_across_overlapping_commands(self, delivery):
        verify_overlap(delivery, estimate(memory_mib=1536), estimate(memory_mib=1024), estimate(memory_mib=512))

    def test_keep_all_requested_cpu_slots_until_the_child_exits(self, delivery):
        verify_overlap(delivery, estimate(cpu=2), estimate(cpu=2), estimate(cpu=1))

    def test_limit_parallel_pytest_to_the_estimated_worker_count_without_double_charging(self, estimated, parallel_runner):
        result = estimated.heavy(1, sys.executable, "-m", "pytest", "-q", "-n", "2", "test_capacity.py", kind="xdist")
        assert_one_worker(estimated, result)

    @pytest.mark.parametrize("workers", ["2", "auto"])
    def test_run_the_checkouts_test_runner_under_the_resource_estimate_with_one_pytest_claim(
        self, estimated, parallel_runner, workers,
    ):
        result = estimated.heavy(1, "./run-tests.py", "test_capacity.py", "--", "-n", workers, kind="xdist")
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
        assert occupy_other_sessions(estimated, 3) == ("held", False)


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
    ("cpu", "./run-tests.py", ["--", "-n", "2"]),
    ("xdist", "./run-tests.py", []),
    ("xdist", "./run-tests.py", ["--", "-n", "0"]),
    ("xdist", "./run-tests.py", ["--", "-n", "2", "-n", "0"]),
    ("xdist", "./run-tests.py", ["-n", "2"]),
    ("xdist", "./other/run-tests.py", ["--", "-n", "2"]),
], ids=["wrong kind", "serial", "zero", "overridden", "missing separator", "lookalike"])
def test_refuse_to_start_a_misidentified_parallel_checkout_runner(estimated, parallel_runner, kind, runner, args):
    other = parallel_runner / "other"
    other.mkdir()
    executable(other / "run-tests.py", '#!/bin/sh\ntouch "$HOME/lookalike"\n')
    result = estimated.heavy(1, runner, "test_capacity.py", *args, kind=kind)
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
    delivery.env["FIXTURE_CPUS"] = "1"
    delivery.tick()
    other = repository(delivery.repo.parent / "invoices")
    shutil.copyfile(ROOT / "conftest.py", other / "conftest.py")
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


def race(*actions):
    barrier = Barrier(len(actions))

    def compete(action):
        barrier.wait(timeout=10)
        return action()

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return list(pool.map(compete, actions))


def assert_hold(reply, reason):
    assert reply.get("status") == "held", reply
    assert reason in reply["reason"].lower(), reply
    assert not reply.get("handoff")
    assert not reply.get("started")


def reservations(delivery):
    records = json.loads((delivery.repo / ".git/worktree-capacity.json").read_text())
    return {entry["item"]: entry["slots"] for entry in records}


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


def checkout_state(delivery):
    return (
        reservations(delivery),
        git(delivery.repo, "show-ref", "--heads"),
        git(delivery.repo, "worktree", "list", "--porcelain"),
    )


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


def test_preserve_an_ignored_draft_on_retry_before_merging_the_second_parent(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={3: [2, 1]})
    first = delivery.publish(2)
    delivery.publish(1)
    reservation = run_lifecycle(delivery, "reserve", "PR-3-task-3", "--helpers", "1", "--integration", "PR-3")
    child = run_lifecycle(
        delivery, "create", "PR-3", "--slot", reservation["integration"][0], "--branch", "feature-3",
        "--base", first, "--kind", "pr", "--destination", "origin/feature-3",
    )
    path = Path(child["path"])
    with (delivery.repo / ".git/info/exclude").open("a") as exclude:
        exclude.write("\nfeature-1.py\n")
    draft = write_hidden_draft(path)
    original = draft.read_bytes()
    refs = git(path, "show-ref", "--head")
    assert delivery.coordinate("status")["prs"] == {}

    reply = delivery.start({"PR-3": [3]})

    assert draft.read_bytes() == original
    assert git(path, "show-ref", "--head") == refs
    assert reply.get("started") == [], reply
    assert delivery.coordinate("status")["prs"] == {}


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


def approval(candidate):
    return {
        **candidate, "approved": True, "checks": candidate["tip"],
        "review": {"verdict": "PASS", "tip": candidate["tip"], "reviewer": "independent"},
    }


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


def interrupt_checkpoint_write(*, delivery, action):
    startup = delivery.repo.parent / "sitecustomize.py"
    startup.write_text(CPU_COUNTS + """
from pathlib import Path
replace_file = os.replace

def interrupt_checkpoint(source, destination, **kwargs):
    if Path(destination).name not in {"worktree-capacity.json"}:
        Path(os.environ["HOME"], "interrupted").touch()
        raise OSError("checkpoint interrupted")
    return replace_file(source, destination, **kwargs)

os.replace = interrupt_checkpoint
""")
    try:
        assert_hold(action(), "interrupted")
    finally:
        startup.write_text(CPU_COUNTS)
    assert (delivery.home / "interrupted").exists()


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


def child_delivery(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3, 4]}, parents={3: [2, 1]})
    first = delivery.publish(2)
    second = delivery.publish(1)
    state = delivery.start({"PR-3": [3, 4]})
    integration = state["prs"]["PR-3"]["integration"]
    assert git(integration["path"], "show", "-s", "--format=%P") == f"{first} {second}"
    return integration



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


@pytest.fixture
def pending_sibling(delivery):
    delivery.describe({1: [1, 2]})
    assert task_ids(delivery.start()) == [1, 2]
    assert delivery.finish(2)["status"] == "ok"
    first = delivery.complete(1)
    delivery.done.append(1)
    delivery.write_plan()
    record = delivery.coordinate("status")["prs"]["PR-1"]
    assert record["pending"] == [2]
    assert record["integration"]["tip"] == first["tip"]
    return record


@pytest.fixture
def interrupted_rebase(*, delivery, pending_sibling):
    worker = pending_sibling["workers"]["2"]
    base = pending_sibling["integration"]["tip"]
    assert git(worker["path"], "rev-parse", "HEAD") == worker["finished_tip"] == worker["tip"]
    interrupt_checkpoint_write(delivery=delivery, action=lambda: delivery.coordinate("prepare", pr="PR-1", task=2))
    assert delivery.coordinate("status")["prs"]["PR-1"] == pending_sibling
    tip = git(worker["path"], "rev-parse", "HEAD")
    assert tip != worker["tip"]
    assert git(worker["path"], "rev-parse", "HEAD^") == base
    assert git(worker["path"], "show", "HEAD:feature-1.py") == "amount = 1"
    assert git(worker["path"], "show", "HEAD:feature-2.py") == "amount = 2"
    return dict(pr="PR-1", task=2, previous_tip=worker["tip"], base_tip=base, tip=tip, approved=True, verified=True)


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


def write_hidden_draft(path):
    draft = path / "feature-1.py"
    if draft.exists():
        draft.write_text("amount = 9\n")
        committed = git(path, "rev-parse", f"HEAD:{draft.name}")
        assert git(path, "hash-object", "--no-filters", draft.name) != committed
        assert git(path, "hash-object", draft.name) == committed
    else:
        assert git(path, "check-ignore", draft.name) == draft.name
        draft.write_text("# private draft\n")
    assert git(path, "status", "--porcelain", "--untracked-files=all") == ""
    return draft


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
