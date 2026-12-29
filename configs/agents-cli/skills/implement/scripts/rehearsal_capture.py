import contextlib
import importlib
import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import time
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(1, str(Path(__file__).resolve().parents[3] / "scripts"))

contract = importlib.import_module("rehearsal_worker")
git_read = contract.git_read
match = contract.match
require = contract.require
HERE = Path(__file__).resolve().parent


def digest(content):
    return {"bytes": len(content), "sha256": sha256(content).hexdigest()}


def observe(root):
    events = []

    def record(event, args):
        if event == "subprocess.Popen":
            program, argv, cwd, _ = args
            require(condition=argv == contract.GIT_QUERY, rule="The status probe may query only the Git directory")
            events.append({"event": event, "argv": argv, "cwd": str(cwd),
                           "resolved": str(Path(shutil.which(program)).resolve(strict=True))})
        if event == "open" and isinstance(args[0], str):
            path, mode, flags = args
            if path.startswith(str(root) + "/") or flags & (os.O_CREAT | os.O_RDWR | os.O_WRONLY):
                events.append({"event": event, "path": path, "mode": mode, "flags": flags})
        if event == "compile" and str(args[1]).startswith(str(root) + "/"):
            content = args[0].encode() if isinstance(args[0], str) else args[0]
            events.append({"event": event, "path": args[1], **digest(content)})
        if event == "exec" and args[0].co_filename.startswith(str(root) + "/"):
            events.append({"event": event, "path": args[0].co_filename})
        if event in {"os.mkdir", "os.rename", "os.remove", "os.rmdir", "os.link", "os.symlink"}:
            events.append({"event": event, "path": str(args[0])})

    sys.addaudithook(record)
    return events


def status(root):
    sys.argv = [str(root / contract.COORDINATOR), "coordinate"]
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        try:
            runpy.run_path(sys.argv[0], run_name="__main__")
        except SystemExit as result:
            return {"argv": sys.argv, "via": "runpy.run_path", "exit": result.code, "stdout": output.getvalue()}
    raise ValueError("Status must exit with the scheduler result")


def capture(checkout, revision, run):
    for name, module in list(sys.modules.items()):
        source = getattr(module, "__file__", None)
        if source and Path(source).resolve().is_relative_to(HERE.parents[2]):
            del sys.modules[name]
    sys.path = [entry for entry in sys.path if not Path(entry).is_relative_to(HERE.parents[2])]
    root = Path(checkout) / contract.ROOT
    request = sys.stdin.read()
    require(condition=json.loads(request) == {"run": run, "event": {"action": "status"}}, rule="Expected status")
    sys.stdin = io.StringIO(request)
    start = time.monotonic_ns()
    events = observe(root)
    instructions = {}
    for name in contract.SKILLS:
        path = root / "skills" / name / "SKILL.md"
        content = path.read_bytes()
        require(condition=f"\nname: {name}\n" in content.decode(), rule=f"Instruction mismatch for {name}")
        instructions[name] = {"source": str(path), "resolved": str(path.resolve(strict=True)), **digest(content)}
    call = status(root)
    return {"pid": os.getpid(), "run": run, "commit": revision, "cwd": str(Path.cwd()), "checkout": checkout,
            "start_ns": start, "stop_ns": time.monotonic_ns(), "skills": instructions, "helper": call,
            "stdin": request, "audit": events}


def verify_sources(checkout, revision):
    require(condition=git_read(checkout, "rev-parse", "HEAD") == revision, rule="Candidate revision changed")
    require(condition=not git_read(checkout, "status", "--porcelain"), rule="Candidate must be clean")
    trusted = HERE.parents[2]
    programs = git_read(checkout, "ls-tree", "-r", "--name-only", "HEAD", str(contract.ROOT))
    for program in programs.splitlines():
        if program.endswith((".py", ".pyc", ".so", ".pyd")):
            target = checkout / program
            source = trusted / target.relative_to(checkout / contract.ROOT)
            require(condition=source.suffix == ".py" and source.is_file() and source.read_bytes() == target.read_bytes(),
                    rule=f"Candidate program does not match the rehearsal revision at {target}")
    files = {}
    for source in trusted.rglob("*.py"):
        relative = source.relative_to(trusted)
        if "tests" in relative.parts or source.is_symlink():
            continue
        target = checkout / contract.ROOT / relative
        if target.is_file():
            require(condition=target.read_bytes() == source.read_bytes(), rule=f"Unexpected program {target}")
            files[target] = digest(source.read_bytes())
    for name in contract.SKILLS:
        path = checkout / contract.ROOT / "skills" / name / "SKILL.md"
        files[path] = digest(path.read_bytes())
    for path in files:
        require(condition=path.resolve(strict=True) == path, rule=f"Unexpected link at {path}")
    return {str(path): value for path, value in files.items()}


def inventory(path):
    return {str(file.relative_to(path)): digest(file.read_bytes()) for file in path.rglob("*") if file.is_file()}


def controls(worker, home, pins):
    checker = runpy.run_path(str(HERE / "check-worktree-rehearsal.py"), init_globals={"match": match, "require": require})
    plan = dict.fromkeys(checker["FIELDS"])
    plan.update(run=worker["run"], capture_checkout=worker["checkout"], commit=worker["commit"],
                worker={key: worker[key] for key in ("cwd", "run", "helper", "stdin")})
    observation = {**plan, "worker": worker}
    events = worker["audit"]
    loaded = {event["path"]: pins[event["path"]] for event in events if event["event"] == "open" and event["path"] in pins}
    contract.compare_worker(plan=plan, worker=worker, pins=loaded)
    redirected = deepcopy(worker)
    helper = Path(worker["checkout"]) / contract.ROOT / contract.READINESS
    alternate = home / ".claude/skills/implement/scripts" / helper.name
    alternate.parent.mkdir(parents=True)
    shutil.copyfile(helper, alternate)
    for event in redirected["audit"]:
        if event.get("path") == str(helper):
            event["path"] = str(alternate)
    withheld = observation.copy()
    del withheld["worker"]
    return {"withheld": attempt(plan, withheld, loaded, checker, home),
            "installed": attempt(plan, {**observation, "worker": redirected}, loaded, checker, home)}


def attempt(plan, receipt, pins, checker, home):
    cwd = Path(plan["worker"]["cwd"])
    queue = cwd / ".git" / f"delivery-{plan['run']}"
    queue.mkdir(exist_ok=True)
    (queue / "pending.json").write_text(json.dumps({"held": ["dispatch"]}))
    trial = {"queue_before": inventory(queue), "settings_before": inventory(home)}
    try:
        checker["check_fields"](plan=plan, observations=receipt)
        contract.compare_worker(plan=plan, worker=receipt["worker"], pins=pins)
    except ValueError as error:
        return {**trial, "exit": 1, "stderr": str(error), "stdout": "", "queue_after": inventory(queue),
                "settings_after": inventory(home), "children": list(map(str, cwd.rglob(".worktrees")))}
    raise ValueError("Worker control reached the queue")


def clean_worker(root, run, checkout, revision):
    fixture = root / "fixture"
    home = root / "worker-home"
    home.mkdir()
    pins = verify_sources(checkout, revision)
    fixture.mkdir()
    env = dict(os.environ, HOME=str(home), PATH=os.defpath)
    subprocess.run(["git", "init", "--template=", "-q"], cwd=fixture, env=env, check=True, timeout=10)
    command = [sys.executable, "-ISB", "-X", f"pycache_prefix={root / 'cache'}", __file__, str(checkout), revision, run]
    response = subprocess.run(command, input=json.dumps({"run": run, "event": {"action": "status"}}),
                              text=True, capture_output=True, cwd=fixture, env=env, timeout=30)
    require(condition=response.returncode == 0, rule=f"Worker failed at {revision}: {response.stderr}")
    worker = json.loads(response.stdout)
    settings = sorted(inventory(home))
    trials = controls(worker, home, pins)
    require(condition=verify_sources(checkout, revision) == pins, rule="Candidate changed during capture")
    return {"worker": worker, "worker_home": str(home), "worker_settings": settings, "worker_controls": trials}


if __name__ == "__main__":
    print(json.dumps(capture(*sys.argv[1:])))
