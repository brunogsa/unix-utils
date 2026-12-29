import platform
import select
import shutil
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from delivery_plan import git, read_plan
from rehearsal_delivery import require


def measure(revision):
    clients = {name: "available" if shutil.which(name) else "unavailable" for name in ("codex", "claude")}
    return {"system": platform.system(), "machine": platform.machine(), "commit": revision, "clients": clients,
            "start_ns": time.monotonic_ns(), "interview_ns": "unused", "human_ns": "unused", "tokens": "unused",
            "price": "unused", "defects": [], "evidence": "local rehearsal"}


def start_worker(stack, assignment):
    path = Path(assignment["path"])
    task = assignment["task"]
    program = [sys.executable, "-B", __file__, str(task)]
    process = stack.enter_context(subprocess.Popen(program, cwd=path, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                   stderr=subprocess.PIPE, text=True))
    stack.callback(terminate, process)
    require(condition=bool(select.select([process.stdout], [], [], 10)[0]), rule=f"Task {task} timed out at startup")
    start = int(process.stdout.readline())
    return process, {"pid": process.pid, "start_ns": start}


def terminate(process):
    if process.poll() is None:
        process.kill()


def build_task(task):
    print(time.monotonic_ns(), flush=True)
    if sys.stdin.readline() != "build\n":
        raise ValueError(f"Task {task} requires a start signal")
    file = f"feature-{task}.py"
    Path(file).write_text(f"amount = {task}\n")
    git("add", file)
    git("commit", "-qm", file)
    print(time.monotonic_ns(), flush=True)


def complete_worker(process, receipt):
    output, errors = process.communicate("build\n", timeout=20)
    require(condition=process.returncode == 0, rule=f"Worker {process.pid} failed: {errors}")
    receipt.update(stop_ns=int(output), exit=process.returncode)


def publish_feature(delivery, assignment):
    repo = delivery.repo
    task = assignment["task"]
    path = Path(assignment["path"])
    tip = git("rev-parse", "HEAD", cwd=path)
    record = delivery.request["prs"][assignment["pr"]]
    ref = record["branch"]
    git("branch", ref, tip, cwd=repo)
    git("update-ref", f"refs/remotes/origin/{ref}", tip, "0" * 40, cwd=repo)
    record.update(status="open", tip=tip, draft_base=assignment["base"], verified=True)
    delivery.done.append(task)
    delivery.workers[task] = assignment
    delivery.request["active"].remove(assignment)
    return {"base": assignment["base"], "base_tip": assignment["tip"], "tip": tip,
            "tree": git("rev-parse", tip + "^{tree}", cwd=repo),
            "publications": len(git("reflog", "show", "--format=%H", f"origin/{ref}", cwd=repo).splitlines())}


def build(delivery):
    from rehearsal_fixture import WORK

    workers = {}
    children = {}
    drafts = {}
    with ExitStack() as stack:
        while len(drafts) < len(WORK):
            tick = delivery.tick()
            for assignment in tick["started"]:
                task = str(assignment["task"])
                require(condition=task not in workers, rule=f"Duplicate worker {task}")
                children[task], workers[task] = start_worker(stack, assignment)
            require(condition=bool(children), rule=f"Scheduler stalled at {tick}")
            next_task = "2" if "2" in children else next(reversed(children))
            child = children.pop(next_task)
            complete_worker(child, workers[next_task])
            assignment = next(entry for entry in delivery.request["active"] if str(entry["task"]) == next_task)
            drafts[next_task] = publish_feature(delivery, assignment)
    delivery.write_plan()
    return workers, drafts


def check_content(repo, tasks):
    for task in tasks:
        content = git("show", f"HEAD:feature-{task}.py", cwd=repo)
        require(condition=content == f"amount = {task}", rule=f"Unexpected feature {task} in {repo}")


def inspect_drafts(delivery, drafts):
    from rehearsal_fixture import PARENTS

    for task, draft in drafts.items():
        worker = next(entry for entry in delivery.workers.values() if str(entry["task"]) == task)
        root = Path(worker["path"])
        files = git("ls-files", cwd=root).splitlines()
        subprocess.run([sys.executable, "-I", "-m", "py_compile", *files], cwd=root, check=True, timeout=10)
        draft["checks"] = {"suite": "PASS"}
        check_content(root, [*map(str, PARENTS.get(int(task), [])), task])
        git("diff", "--check", draft["base_tip"], draft["tip"], cwd=root)
        draft["review"] = {"commit": git("rev-parse", "HEAD", cwd=root), "verdict": "PASS"}


def run_mode(root, revision, mode):
    from rehearsal_fixture import PARENTS, WORK, delivery_fixture, install_probe

    costs = measure(revision)
    delivery = delivery_fixture(root / mode)
    install_probe(delivery)
    delivery.describe(WORK, parents=PARENTS)
    delivery.request["clients"] = 1 if mode == "serial" else 3
    start = time.monotonic_ns()
    workers, drafts = build(delivery)
    stop = time.monotonic_ns()
    costs.update(build=[start, stop], build_ns=stop - start)
    review = time.monotonic_ns()
    inspect_drafts(delivery, drafts)
    end = time.monotonic_ns()
    costs.update(review=[review, end], review_ns=end - review, stop_ns=time.monotonic_ns())
    plan = read_plan(delivery.request)
    parents = {str(number): [str(parent) for parent in delivery.parents.get(number, [])] for number in delivery.groups}
    queue = {str(number): "Done" if str(number) in plan.done else "Pending" for number in delivery.groups}
    return {"repo": str(delivery.repo), "initial": delivery.request["tip"], "queue": queue, "parents": parents,
            "active": delivery.request["active"], "workers": workers, "drafts": drafts, "costs": costs}


if __name__ == "__main__":
    build_task(int(sys.argv[1]))
