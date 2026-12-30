import importlib
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

import implement_cli_support as support

sys.path.insert(0, str(support.SCRIPTS_DIR.parents[2] / "scripts/tests"))
sys.path.insert(0, str(support.SCRIPTS_DIR.parents[2] / "scripts"))
sys.path.insert(0, str(support.SCRIPTS_DIR.parents[2] / "lib"))
from checkout.reserved_checkout import LIFECYCLE as LIFECYCLE
from shell_stub import cached_executable

linux_capacity = importlib.import_module("linux_capacity")

SCHEDULER = support.SCRIPTS_DIR / "schedule-ready-work.py"
HARNESS_ROOT = SCHEDULER.parents[3]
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


@pytest.fixture(scope="session")
def scheduler_seed(tmp_path_factory):
    repo = repository(tmp_path_factory.mktemp("scheduler") / "project")
    return repo, git(repo, "rev-parse", "HEAD")


@pytest.fixture(scope="session")
def headroom_launcher():
    launcher = cached_executable(FAKE_MACHINE)
    launcher.chmod(0o500)
    return launcher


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
    def __init__(self, root, env, *, seed=None):
        if seed is None:
            self.repo = repository(root / "project")
            tip = git(self.repo, "rev-parse", "HEAD")
        else:
            source, tip = seed
            self.repo = shutil.copytree(source, root / "project").resolve()
        self.env = env
        self.plan = root / "plan_payments.md"
        self.groups = {1: [1], 2: [2]}
        self.parents = {}
        self.needs = {}
        self.done = []
        self.workers = {}
        self.request = {
            "plan": str(self.plan), "run": "payments", "mode": "merge", "clients": 6,
            "authorized": True, "base": "main", "tip": tip,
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


@pytest.fixture(name="delivery")
def delivery_fixture(tmp_path, scheduler_seed, headroom_launcher):
    env = support.isolated_env(tmp_path)
    env.update(PATH=f"{tmp_path}:{env['PATH']}", PYTHONPATH=str(tmp_path), FIXTURE_CPUS="5")
    env["FIXTURE_LINUX"] = str(tmp_path)
    (tmp_path / "sitecustomize.py").write_text(CPU_COUNTS + linux_capacity.LINUX_FILE_READS)
    launcher = tmp_path / "uv"
    launcher.symlink_to(headroom_launcher)
    preflight = subprocess.run([launcher, "--version"], env=env, timeout=10)
    assert preflight.returncode == 127
    assert not (Path(env["HOME"]) / "probes").exists()
    executable(tmp_path / "gh", '#!/bin/sh\nexit 1\n')
    run = Delivery(tmp_path, env, seed=scheduler_seed)
    run.describe({1: [1], 2: [2]})
    return run


def launch_probe(delivery, task):
    marker = delivery.home / f"worker-{task}"
    result = delivery.heavy(task, sys.executable, "-c", "import sys, pathlib; pathlib.Path(sys.argv[1]).touch()", str(marker))
    return result["status"], marker.exists()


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


def checkout_state(delivery):
    return (
        reservations(delivery),
        git(delivery.repo, "show-ref", "--heads"),
        git(delivery.repo, "worktree", "list", "--porcelain"),
    )


def approval(candidate):
    return {
        **candidate, "approved": True, "checks": candidate["tip"],
        "review": {"verdict": "PASS", "tip": candidate["tip"], "reviewer": "independent"},
    }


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


def child_delivery(delivery):
    delivery.describe({1: [1], 2: [2], 3: [3, 4]}, parents={3: [2, 1]})
    first = delivery.publish(2)
    second = delivery.publish(1)
    state = delivery.start({"PR-3": [3, 4]})
    integration = state["prs"]["PR-3"]["integration"]
    assert git(integration["path"], "show", "-s", "--format=%P") == f"{first} {second}"
    return integration


@pytest.fixture(name="pending_sibling")
def pending_sibling_fixture(delivery):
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


@pytest.fixture(name="interrupted_rebase")
def interrupted_rebase_fixture(*, delivery, pending_sibling):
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
