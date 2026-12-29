import json
import os
import shutil
import subprocess
import sys
from contextlib import ExitStack, contextmanager
from hashlib import sha256

import pytest

from delivery_plan import git
from rehearsal_fixture import LIFE, LIFECYCLE, index_path, registrations, repository, slots, write_sample, writer


def branches(repo):
    output = git("for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads", cwd=repo)
    return dict(line.split() for line in output.splitlines())


def state(repo):
    refs = branches(repo)
    return {"refs": refs, "pr_refs": {name: tip for name, tip in refs.items() if name.startswith("draft-")},
            "reservations": slots(repo), "registrations": registrations(repo)}


def files_at(path):
    return {str(name.relative_to(path)): sha256(data if isinstance(data, bytes) else os.fsencode(data)).hexdigest()
            for name, data in LIFE["checkout_bytes"](path).items()}


def retained(repo, result):
    path = result.path
    identity = path.lstat()
    return {**state(repo), "path": str(path), "branch": git("branch", "--show-current", cwd=path),
            "slot": result.slot, "identity": [identity.st_dev, identity.st_ino], "files": files_at(path),
            "index": index_path(path), "staged": git("ls-files", "--stage", cwd=path),
            "journal": json.loads((repo.parent / "journal.json").read_text())}


def execute_cleanup(repo, result, action):
    argv = [sys.executable, LIFECYCLE, "cleanup", "--run", "spring", "--item", "orders",
            "--slot", result.slot, "--accepted-tip", result.tip]
    if action != "writer":
        argv.append("--stopped")
    with subprocess.Popen(argv, cwd=repo, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=dict(os.environ, FAULT=action)) as child:
        stdout, stderr = child.communicate(timeout=30)
    if child.returncode < 0:
        return {"pid": child.pid, "exit": child.returncode, "status": "interrupted", "diagnostic": stderr}
    reply = json.loads(stdout)
    description = " ".join(str(reply.get(field, "")) for field in ("path", "branch", "reason"))
    return {"pid": child.pid, "exit": child.returncode, "status": reply["status"], "diagnostic": description}


@contextmanager
def monitor(repo):
    with pytest.MonkeyPatch.context() as changes:
        location = repo.parent / "observed"
        location.mkdir()
        real = shutil.which("git")
        if real is None:
            raise ValueError("Cleanup requires Git")
        launcher = location / "git"
        launcher.write_text("""#!/bin/sh
case " $* " in
  *" worktree remove "*)
    if [ "$FAULT" = fail ]; then echo "removal refused" >&2; exit 1; fi
    "$REAL_GIT" "$@" || exit 1
    echo remove >> "$EFFECTS"
    if [ "$FAULT" = interrupt ]; then kill -KILL "$PPID"; fi
    exit 0 ;;
esac
exec "$REAL_GIT" "$@"
""")
        launcher.chmod(0o700)
        changes.setenv("PATH", str(location), prepend=os.pathsep)
        changes.setenv("REAL_GIT", real)
        changes.setenv("EFFECTS", str(repo.parent / "effects"))
        yield


def accept(repo):
    start = git("rev-parse", "HEAD", cwd=repo)
    result = LIFE["completed_work"](repo, "--destination", "main")
    git("merge", "--ff-only", result.tip, cwd=repo)
    effects = repo.parent / "effects"
    effects.write_text("integrate\n")
    git("branch", "draft-1", start, cwd=repo)
    git("branch", "draft-2", result.tip, cwd=repo)
    remote = repo.parent / "origin.git"
    git("init", "--template=", "-q", "--bare", str(remote), cwd=repo)
    git("remote", "add", "origin", str(remote), cwd=repo)
    git("push", "-q", "origin", "draft-1", "draft-2", cwd=repo)
    with effects.open("a") as ledger:
        ledger.write("publish\n")
    journal = {"accepted": result.tip, "destination": "main", "pr_refs": state(repo)["pr_refs"],
               "effects": effects.read_text().splitlines()}
    (repo.parent / "journal.json").write_text(json.dumps(journal))
    return result


def protect(result, repo, risk):
    path = result.path
    if risk == "ignored":
        (repo / ".git/info").mkdir(exist_ok=True)
        with (repo / ".git/info/exclude").open("a") as rules:
            rules.write("\nsecret\n")
        (path / "secret").write_bytes(b"private")
    elif risk in {"staged", "unstaged"}:
        (path / "invoice").write_text(risk)
        if risk == "staged":
            git("add", "invoice", cwd=path)
    elif risk == "untracked":
        (path / "notes").write_text(risk)
    elif risk == "symlink":
        (path / "link").symlink_to(repo / "invoice")
    elif risk == "destination":
        git("switch", "--detach", "-q", cwd=repo)
        git("branch", "-f", "main", "HEAD^", cwd=repo)


def trial(repo, result, risk, sibling, path):
    first = write_sample(sibling, path)
    protect(result, repo, risk)
    with ExitStack() as stack:
        active = None
        initial = 0
        if risk == "writer":
            active = stack.enter_context(writer(result.path))
            initial = write_sample(active, result.path)
            (result.path / "activity").unlink()
        before = retained(repo, result)
        reply = execute_cleanup(repo, result, risk)
        after = retained(repo, result)
        if active is not None:
            write_sample(active, result.path)
            reply.update(writer_pid=active.pid, initial_bytes=initial)
    last = write_sample(sibling, path)
    effects = (repo.parent / "effects").read_text().splitlines()
    return {**reply, "before": before, "after": after, "trigger": risk, "sibling_writes": [first, last],
            "removals": [event for event in effects if event == "remove"]}


def protected_trials(root):
    root.mkdir()
    results = {}
    for risk in ("ignored", "staged", "unstaged", "untracked", "symlink", "destination", "writer"):
        repo = repository(root / risk)
        result = accept(repo)
        path, _ = LIFE["checkout"](repo, "sibling")
        with writer(path) as sibling, monitor(repo):
            results[risk] = trial(repo, result, risk, sibling, path)
    return results


def recover(root):
    repo = repository(root)
    result = accept(repo)
    sibling_path, slot = LIFE["checkout"](repo, "sibling")
    journal = root / "journal.json"
    with writer(sibling_path) as sibling, monitor(repo):
        first = write_sample(sibling, sibling_path)
        failed = trial(repo, result, "fail", sibling, sibling_path)
        sibling_data = {"pid": sibling.pid, "path": str(sibling_path), "slot": slot, "index": index_path(sibling_path),
                        "writes_before": first, "writes_after": write_sample(sibling, sibling_path)}
        failed["sibling"] = sibling_data
        interruption = execute_cleanup(repo, result, "interrupt")
        interrupted = {**interruption, **state(repo), "journal": json.loads(journal.read_text())}
        resumed = execute_cleanup(repo, result, "resume")
        retry = execute_cleanup(repo, result, "resume")
        resumed.update(state(repo), journal=json.loads(journal.read_text()),
                       sibling={**sibling_data, "writes_after": write_sample(sibling, sibling_path)})
    return {"accepted": result.tip, "failed": failed, "interrupted": interrupted, "resumed": resumed,
            "pr_refs": failed["before"]["pr_refs"], "effects": (root / "effects").read_text().splitlines(),
            "attempts": [entry["status"] for entry in (failed, interrupted, resumed, retry)]}
