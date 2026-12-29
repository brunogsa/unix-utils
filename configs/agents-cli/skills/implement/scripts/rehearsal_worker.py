import json
from hashlib import sha256
from pathlib import Path

from rehearsal_delivery import git_read, match, require


ROOT = Path("configs/agents-cli")
SKILLS = ("implement", "git-worktrees", "swarm", "dispatch-and-verify-agent")
COORDINATOR = "skills/implement/scripts/schedule-ready-work.py"
READINESS = "skills/implement/scripts/check-pr-dependencies-ready.py"
REPEATED_LOADS = ("scripts/plan_tasks/plan-section.py", "scripts/parse-fences.py")
GIT_QUERY = ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"]
DARWIN_READ_FLAGS = 16777216
LINUX_READ_FLAGS = 524288
DARWIN_LOCK_FLAGS = 16777985
LINUX_ARM64_LOCK_FLAGS = 557121
LINUX_GENERIC_LOCK_FLAGS = 655425
LOCK_FLAGS_BY_READ = {
    DARWIN_READ_FLAGS: {DARWIN_LOCK_FLAGS},
    LINUX_READ_FLAGS: {LINUX_ARM64_LOCK_FLAGS, LINUX_GENERIC_LOCK_FLAGS},
}


def pinned_files(plan):
    checkout = Path(plan["checkout"])
    capture = Path(plan["capture_checkout"])
    require(condition=capture.is_absolute() and ".." not in capture.parts, rule="capture checkout must be absolute")
    pins = {}
    for source, metadata in plan["files"].items():
        local = Path(source)
        relative = local.relative_to(checkout)
        require(condition=relative.is_relative_to(ROOT) and local.resolve(strict=True) == local, rule=f"file redirected {source}")
        content = local.read_bytes()
        blob = git_read(checkout, "rev-parse", "HEAD:" + relative.as_posix())
        match(field="file blob", actual=git_read(checkout, "hash-object", "--no-filters", "--", str(local)), expected=blob)
        digest = {"bytes": len(content), "sha256": sha256(content).hexdigest()}
        match(field=f"file {source}", actual=metadata, expected={"gitBlob": blob, **digest})
        pins[str(capture / relative)] = digest
    return pins


def skill_records(*, root, pins):
    skills = {}
    for name in SKILLS:
        path = str(root / "skills" / name / "SKILL.md")
        require(condition=path in pins, rule=f"file missing from pinned skills {name}")
        skills[name] = {"source": path, "resolved": path, **pins[path]}
    return skills


def verify_call(*, worker, root):
    match(field="worker stdin", actual=json.loads(worker["stdin"]), expected={"run": worker["run"], "event": {"action": "status"}})
    helper = worker["helper"]
    match(field="worker helper", actual={key: value for key, value in helper.items() if key != "stdout"},
          expected={"argv": [str(root / COORDINATOR), "coordinate"], "via": "runpy.run_path", "exit": 0})
    match(field="worker result", actual=json.loads(helper["stdout"]), expected={"status": "ok", "started": [], "held": [], "prs": {}})


def verify_lock(*, events, cwd, run, allowed_flags):
    area = cwd / ".git" / f"delivery-{run}"
    match(field="worker lock directory", actual=events[0], expected={"event": "os.mkdir", "path": str(area)})
    flags = events[1]["flags"]
    require(condition=type(flags) is int and flags in allowed_flags, rule="worker lock flags must match the read platform")
    match(field="worker lock", actual=events[1:], expected=[{"event": "open", "path": str(area / "coordinator.lock"),
                                       "mode": None, "flags": flags}])


def verify_git_query(*, events, cwd, run, lock_flags):
    executable = Path(events[0]["resolved"])
    require(condition=executable.is_absolute() and executable.name == "git", rule="worker requires resolved Git")
    match(field="worker Git query", actual=events[0], expected={"event": "subprocess.Popen", "argv": GIT_QUERY,
                                          "cwd": str(cwd), "resolved": str(executable)})
    if events[1:]:
        verify_lock(events=events[1:], cwd=cwd, run=run, allowed_flags=lock_flags)


def verify_program(*, events, pins):
    path = events[0]["path"]
    require(condition=path in pins and path.endswith(".py"), rule=f"worker requires a pinned helper at {path}")
    match(field="worker compiled bytes", actual=events[0], expected={"event": "compile", "path": path, **pins[path]})
    match(field="worker execution", actual=events[1:], expected=[{"event": "exec", "path": path}])
    return path


def verify_reads(*, events, pins, read_flags):
    opened = set()
    executed = []
    for offset, event in enumerate(events):
        path = event["path"]
        if event["event"] == "open":
            match(field="worker read", actual=event, expected={"event": "open", "path": path, "mode": "r", "flags": read_flags})
            require(condition=path in pins, rule=f"worker opened an unpinned file {path}")
            opened.add(path)
        elif event["event"] == "compile":
            require(condition=path in opened, rule=f"worker did not read {path} before compilation")
            executed.append(verify_program(events=events[offset:offset + 2], pins=pins))
            opened.remove(path)
        else:
            require(condition=offset and events[offset - 1]["event"] == "compile", rule=f"worker unexpected event {event['event']}")
    match(field="worker opened files", actual=sorted(opened), expected=sorted(path for path in pins if not path.endswith(".py")))
    return executed


def verify_audit(*, worker, pins, root, reads):
    events = worker["audit"]
    subprocesses = [i for i, event in enumerate(events) if event["event"] == "subprocess.Popen"]
    require(condition=len(subprocesses) == 1, rule="worker requires a single Git query")
    boundary = subprocesses[0]
    read_flags = events[0]["flags"]
    require(condition=type(read_flags) is int and read_flags in LOCK_FLAGS_BY_READ, rule="worker requires approved read flags")
    lock_flags = LOCK_FLAGS_BY_READ[read_flags]
    verify_git_query(events=events[boundary:], cwd=Path(worker["cwd"]), run=worker["run"], lock_flags=lock_flags)
    executed = verify_reads(events=events[:boundary], pins=pins, read_flags=read_flags)
    match(field="worker instructions", actual=[event["path"] for event in events[:len(reads)]], expected=reads)
    helpers = list(pins.keys() - set(reads))
    helpers.extend(str(root / relative) for relative in REPEATED_LOADS)
    match(field="worker helpers", actual=sorted(executed), expected=sorted(helpers))
    match(field="worker entry point", actual=executed[0], expected=str(root / COORDINATOR))
    require(condition=str(root / READINESS) in executed, rule="worker must execute the dependency check")
    return executed


def compare_worker(*, plan, worker, pins):
    contract = plan["worker"]
    match(field="worker fields", actual=sorted(worker), expected=sorted([
        "pid", "run", "commit", "cwd", "checkout", "start_ns", "stop_ns", "skills", "helper", "stdin", "audit",
    ]))
    match(field="worker contract", actual={key: worker[key] for key in ("cwd", "run", "helper", "stdin")}, expected=contract)
    match(field="worker run", actual=worker["run"], expected=plan["run"])
    match(field="worker commit", actual=worker["commit"], expected=plan["commit"])
    match(field="worker checkout", actual=worker["checkout"], expected=plan["capture_checkout"])
    require(condition=Path(worker["cwd"]).is_absolute() and Path(worker["cwd"]).parent.name == plan["run"],
            rule="worker fixture must belong to its run")
    require(condition=type(worker["pid"]) is int and worker["pid"] > 0, rule="worker pid must be positive")
    root = Path(plan["capture_checkout"]) / ROOT
    skills = skill_records(root=root, pins=pins)
    match(field="worker skills", actual=worker["skills"], expected=skills)
    verify_call(worker=worker, root=root)
    reads = [skill["resolved"] for skill in skills.values()]
    executed = verify_audit(worker=worker, pins=pins, root=root, reads=reads)
    return {"run": worker["run"], "commit": worker["commit"], "reads": reads,
            "executed": executed, "helper": worker["helper"]}
