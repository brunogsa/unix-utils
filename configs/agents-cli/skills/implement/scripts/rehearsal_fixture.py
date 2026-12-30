import json
import os
import runpy
import select
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

from delivery_plan import git
from rehearsal_delivery import require


HERE = Path(__file__).resolve().parent
TESTS = HERE / "tests"
AGENTS = HERE.parents[2]
SCHEDULER = HERE / "schedule-ready-work.py"
sys.path.insert(0, str(TESTS))
SCHEDULE = runpy.run_path(str(TESTS / "schedule-ready-work.test.py"))
LIFECYCLE = SCHEDULE["LIFECYCLE"]
LIFE = runpy.run_path(str(LIFECYCLE.parent / "tests/worktree-lifecycle.test.py"))
PLAN_AND_AUTHORITY_SECONDS_PER_ATTEMPT = 3
WORK = {1: [1], 2: [2], 3: [3], 4: [4]}
PARENTS = {3: [2]}
NOW = "2026-01-01T12:00:00+0000"


class Delivery(SCHEDULE["Delivery"]):
    def invoke(self, *args, event=None):
        attempts = self.request["attempts"]
        if args != ("tick",) or attempts == 1:
            return super().invoke(*args, event=event)

        check_seconds = self.request["timeout_seconds"] + PLAN_AND_AUTHORITY_SECONDS_PER_ATTEMPT
        wait_seconds = (attempts - 1) * self.request["retry_seconds"]
        response = subprocess.run(
            [sys.executable, SCHEDULER, *args], cwd=self.repo, env=self.env,
            input=json.dumps(self.request), text=True, capture_output=True,
            timeout=attempts * check_seconds + wait_seconds,
        )
        assert response.returncode == 0, response.stderr
        return json.loads(response.stdout)


def isolate(root):
    original = dict(os.environ)
    for name in ("home", "tmp", "bin"):
        (root / name).mkdir(mode=0o700)
    os.environ.clear()
    os.environ.update(
        PATH=original["PATH"], HOME=str(root / "home"), TMPDIR=str(root / "tmp"),
        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="file", GIT_AUTHOR_DATE=NOW, GIT_COMMITTER_DATE=NOW,
        PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", LC_ALL="C",
    )


def repository(root):
    root.mkdir(parents=True)
    repo = LIFE["repository"](root / "project")
    git("update-ref", "refs/remotes/origin/main", "HEAD", cwd=repo)
    return repo


def delivery_fixture(root):
    root.mkdir()
    env = SCHEDULE["support"].isolated_env(root)
    env.update(os.environ)
    env.update(HOME=str(root / "home"), PATH=f"{root}:{os.environ['PATH']}")
    SCHEDULE["executable"](root / "gh", "#!/bin/sh\nexit 1\n")
    fixture = Delivery(root, env)
    git("commit", "--amend", "--allow-empty", "--reset-author", "--no-edit", "-q", cwd=fixture.repo)
    fixture.request["tip"] = git("rev-parse", "HEAD", cwd=fixture.repo)
    git("update-ref", "refs/remotes/origin/main", "HEAD", cwd=fixture.repo)
    fixture.request["timeout_seconds"] = 8
    return fixture


def install_probe(delivery):
    checker = delivery.repo.parent / "uv"
    SCHEDULE["executable"](checker, SCHEDULE["FAKE_MACHINE"])
    delivery.env.update(PYTHONPATH=str(checker.parent), FIXTURE_CPUS="3", FIXTURE_LINUX=str(checker.parent))
    (checker.parent / "sitecustomize.py").write_text(
        SCHEDULE["CPU_COUNTS"] + SCHEDULE["linux_capacity"].LINUX_FILE_READS
    )
    return checker


def registrations(repo):
    lines = git("worktree", "list", "--porcelain", cwd=repo).splitlines()
    return [line.removeprefix("worktree ") for line in lines if line.startswith("worktree ")]


def reservations(repo):
    return json.loads((repo / ".git/worktree-capacity.json").read_text())


def slots(repo):
    if not (repo / ".git/worktree-capacity.json").exists():
        return []
    return [slot for entry in reservations(repo) for slot in entry["slots"]]


def index_path(path):
    return git("rev-parse", "--path-format=absolute", "--git-path", "index", cwd=path)


@contextmanager
def writer(path):
    with subprocess.Popen(["sh", "-c", "while read -r line; do echo x >> activity; echo ok; done"],
                          cwd=path, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        try:
            yield process
        finally:
            if process.stdin is not None:
                process.stdin.close()
            process.wait(timeout=5)


def write_sample(process, path):
    target = path / "activity"
    process.stdin.write(b"write\n")
    process.stdin.flush()
    require(condition=bool(select.select([process.stdout], [], [], 5)[0]), rule=f"Writer stalled at {path}")
    require(condition=process.stdout.readline() == b"ok\n", rule=f"Writer stopped at {path}")
    return target.stat().st_size
