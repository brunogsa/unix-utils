import importlib
import json
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from typing import Any, NamedTuple

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import implement_cli_support as support

SCRIPT = support.SCRIPTS_DIR / "check-worktree-rehearsal.py"
sys.path.insert(0, str(SCRIPT.parent))
delivery_checks = importlib.import_module("rehearsal_delivery")
discovery_checks = importlib.import_module("rehearsal_discovery")
worker_checks = importlib.import_module("rehearsal_worker")
SKILLS = ("implement", "git-worktrees", "swarm", "dispatch-and-verify-agent")
HELPERS = (
    "skills/implement/scripts/schedule-ready-work.py",
    "skills/implement/scripts/assignment_checkout.py",
    "skills/implement/scripts/delivery_plan.py",
    "skills/implement/scripts/check-pr-dependencies-ready.py",
    "scripts/plan_tasks/parse-pr-breakdown.py",
    "scripts/plan_tasks/plan-section.py",
    "scripts/parse-fences.py",
    "scripts/plan_tasks/parse-task-dependencies.py",
    "scripts/plan_tasks/plan-section.py",
    "scripts/parse-fences.py",
    "lib/checkout/reserved_checkout.py",
    "scripts/quality_metrics/__init__.py",
    "scripts/quality_metrics/tools.py",
    "skills/implement/scripts/delivery_checkpoint.py",
    "skills/implement/scripts/draft_publication.py",
    "skills/implement/scripts/task_integration.py",
    "lib/checkout/checkout_inventory.py",
    "scripts/worktree_capacity.py",
    "scripts/quality_metrics/atomic_write.py",
    "skills/implement/scripts/worker_recovery.py",
    "skills/implement/scripts/machine_headroom.py",
    "lib/machine/headroom.py",
)
ROOT = "configs/agents-cli"
CODEX = "codex-all"
CLAUDE = "claude-all"
CHILDREN = ("5", "6", "17")
RUN = "worker-lakeview"
BASES = {"1": "master", "2": "master", "3": "draft-2", "4": "draft-3",
         "5": "draft-4", "6": "draft-4", "17": "draft-4"}


def git(*args, repo):
    if args[0] in {"ls-tree", "status"}:
        return delivery_checks.git_read(repo, *args)
    return subprocess.check_output(
        ["git", "-C", repo, "-c", "user.name=Casey", "-c", "user.email=casey@example.org",
         "-c", "commit.gpgsign=false", "-c", "maintenance.auto=false", *args],
        env=support.isolated_env(repo.parent), text=True,
    ).strip()


def seed_checkout(repo):
    repo.mkdir()
    git("init", "--template=", "-q", "-b", "master", repo=repo)
    git("commit", "--allow-empty", "-qm", "Base", repo=repo)
    git("update-ref", "refs/remotes/origin/master", "HEAD", repo=repo)
    for number, base in list(BASES.items())[:4]:
        branch = f"draft-{number}"
        git("switch", "-qc", branch, base, repo=repo)
        (repo / f"change-{number}").write_text(branch)
        if number == "4":
            for name in SKILLS:
                skill = repo / ROOT / "skills" / name / "SKILL.md"
                skill.parent.mkdir(parents=True)
                skill.write_text(f"---\nname: {name}\n---\nRun {name} in isolation.\n")
            for relative in dict.fromkeys(HELPERS):
                helper = repo / ROOT / relative
                helper.parent.mkdir(exist_ok=True, parents=True)
                helper.write_text(f'print("{helper.stem}")\n')
        git("add", ".", repo=repo)
        git("commit", "-qm", branch, repo=repo)
        git("update-ref", f"refs/remotes/origin/{branch}", "HEAD", repo=repo)


def pinned_files(repo):
    files = {}
    for row in git("ls-tree", "-r", "HEAD", ROOT, repo=repo).splitlines():
        header, name = row.split("\t")
        source = repo / name
        content = source.read_bytes()
        files[str(source)] = {
            "gitBlob": header.split()[2], "bytes": len(content), "sha256": sha256(content).hexdigest(),
        }
    return files


def worker_record(*, repo, commit, files, cwd):
    skills = {}
    audit = []
    for name in SKILLS:
        path = str(repo / ROOT / "skills" / name / "SKILL.md")
        skills[name] = {"source": path, "resolved": path, "bytes": files[path]["bytes"],
                        "sha256": files[path]["sha256"]}
        audit.append({"event": "open", "path": path, "mode": "r", "flags": 16777216})
    for relative in HELPERS:
        path = str(repo / ROOT / relative)
        for _ in range(3 if "-" in Path(relative).name else 1):
            audit.append({"event": "open", "path": path, "mode": "r", "flags": 16777216})
        audit.extend([
            {"event": "compile", "path": path, "bytes": files[path]["bytes"], "sha256": files[path]["sha256"]},
            {"event": "exec", "path": path},
        ])
    audit.append({"event": "subprocess.Popen", "argv": ["git", "rev-parse", "--path-format=absolute",
                  "--git-common-dir"], "cwd": str(cwd), "resolved": "/usr/bin/git"})
    helper = {"argv": [str(repo / ROOT / HELPERS[0]), "coordinate"], "via": "runpy.run_path",
              "exit": 0, "stdout": '{"status": "ok", "started": [], "held": [], "prs": {}}\n'}
    return {
        "pid": 45302, "run": RUN, "commit": commit, "cwd": str(cwd), "checkout": str(repo),
        "start_ns": 20070148135875, "stop_ns": 20070441711916, "skills": skills,
        "helper": helper, "stdin": json.dumps({"run": RUN, "event": {"action": "status"}}), "audit": audit,
    }


def codex_probe(request):
    cwd = request["cwd"]
    request["requests"] = [
        {"method": "initialize", "id": 1, "params": {"clientInfo": {"name": "offline_discovery",
         "title": "Local skill discovery", "version": "1"}, "capabilities": {"experimentalApi": True}}},
        {"method": "initialized", "params": {}},
        {"method": "skills/list", "id": 2, "params": {"cwds": [cwd], "forceReload": True}},
        {"method": "hooks/list", "id": 3, "params": {"cwds": [cwd]}},
    ]
    request["command"] = ["/usr/bin/codex", "app-server", "--stdio", "--disable", "hooks", "--disable", "plugins",
                          "--disable", "remote_plugin"]
    skills = [{"name": name, "scope": "user", "enabled": True, "path": source["resolved"], "pluginId": None}
              for name, source in request["selected"].items()]
    return [
        {"id": 1, "result": {"userAgent": "offline_discovery/0.180.0 (Mac OS 26.7.5; arm64)",
                             "codexHome": request["environment"]["CODEX_HOME"],
                             "platformFamily": "unix", "platformOs": "macos"}},
        {"id": 2, "result": {"data": [{"cwd": cwd, "skills": skills, "errors": []}]}},
        {"id": 3, "result": {"data": [{"cwd": cwd, "hooks": [], "warnings": [], "errors": []}]}},
    ]


def claude_probe(request):
    request["requests"] = [{"type": "control_request", "request_id": "discovery",
                            "request": {"subtype": "initialize", "hooks": {}, "sdkMcpServers": []}}]
    request["command"] = [
        "/usr/bin/claude", "--print", "--verbose", "--input-format", "stream-json", "--output-format",
        "stream-json", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--setting-sources",
        "user", "--tools", "", "--no-session-persistence", "--debug-file", str(Path(request["cwd"]).parent / "debug.log"),
    ]
    commands = [{"name": "compact", "builtin": True}]
    if "implement" in request["selected"]:
        commands.extend([{"name": "git-worktrees", "source": "user"}, {"name": "implement", "source": "user"}])
    reply = {"commands": commands, "claude_code_version": "2.1.353", "pid": 78345}
    return [{"type": "control_response", "response": {"subtype": "success", "request_id": "discovery",
                                                      "response": reply}}]


def managed_source(root):
    return str(root / "policy" / "skills")


def sandbox_command(*, home, command):
    binary = command[0]
    return [
        "/usr/bin/sandbox-exec", "-D", f"BOX={home.parent}", "-D", f"BIN={binary}", "-p",
        '(version 1) (deny default) (allow process-exec (literal (param "BIN")))', *command,
    ]


def discovery_records(*, tmp_path, worker, versions):
    probes = {}
    for label, names in [(CODEX, SKILLS), ("claude-none", []), ("claude-swarm", ["swarm"]),
                         ("claude-dispatch", ["dispatch-and-verify-agent"]), (CLAUDE, SKILLS)]:
        client = label.split("-")[0]
        home = tmp_path / label / "home"
        root = home / f".{client}"
        config_key = "CODEX_HOME" if client == "codex" else "CLAUDE_CONFIG_DIR"
        selected = {name: {"path": str(root / "skills" / name / "SKILL.md"),
                           "resolved": worker["skills"][name]["resolved"],
                           "sha256": worker["skills"][name]["sha256"]} for name in names}
        request = {"client": client, "version": versions[client], "versionStderr": "", "selected": selected,
                   "environment": {"HOME": str(home), config_key: str(root)}, "cwd": str(home.parent / "work")}
        response = codex_probe(request) if client == "codex" else claude_probe(request)
        request["command"] = sandbox_command(home=home, command=request["command"])
        pid = 78345 + len(probes)
        probe = {"input": request, "exit": {"pid": pid, "exit": 0}, "stdout": response, "stderr": ""}
        if client == "claude":
            response[0]["response"]["response"]["pid"] = pid
            count = len(names)
            probe["debug"] = (
                f"[DEBUG] Loading skills from: managed={managed_source(tmp_path)}, "
                f"user={root}/skills, project=[]\n"
                f"[DEBUG] Loaded {count} unique skills ({count} unconditional, 0 conditional, managed: 0, "
                f"user: {count}, project: 0, additional: 0, legacy commands: 0)\n"
                f"[DEBUG] getSkills returning: {count} skill dir commands, 0 plugin skills, "
                "33 bundled skills, 1 builtin plugin skills\n"
            )
        probes[label] = probe
    return probes


def discovery_approvals(*, root, plan, probes):
    approvals = {}
    for label, probe in probes.items():
        raw = json.dumps(probe, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        approvals[label] = {
            "run": plan["run"], "stage": plan["stage"], "commit": plan["commit"],
            "sha256": sha256(raw.encode("utf-8")).hexdigest(),
            "command": list(probe["input"]["command"]),
            "managed": managed_source(root) if label.startswith("claude-") else None,
        }
    return approvals


def delivery(repo):
    refs = dict(line.split() for line in git("for-each-ref", "--format=%(refname:short) %(objectname)",
                                            "refs/heads", repo=repo).splitlines())
    drafts = []
    for number, base in BASES.items():
        branch = f"draft-{number}"
        parent = {"3": ["2"], "4": ["3"], "5": ["4"], "6": ["4"], "17": ["4"]}.get(number, [])
        drafts.append({"id": number, "branch": branch, "base": base, "base_tip": refs[base],
                       "tip": refs.get(branch), "parents": parent, "gates": ["6"] if number in CHILDREN else [],
                       "tasks": [{"1": "2", "2": "3", "3": "4", "4": "5", "5": "7", "6": "8", "17": "19"}[number]],
                       "status": "open" if branch in refs else "pending"})
    return drafts


def records(tmp_path, *, seed=None) -> tuple[dict[str, Any], dict[str, Any]]:
    tmp_path = tmp_path.resolve()
    repo = tmp_path / "candidate"
    if seed is None:
        seed_checkout(repo)
    else:
        shutil.copytree(seed, repo)
    commit = git("rev-parse", "HEAD", repo=repo)
    files = pinned_files(repo)
    cwd = tmp_path / RUN / "fixture"
    cwd.mkdir(parents=True)
    worker = worker_record(repo=repo, commit=commit, files=files, cwd=cwd)
    versions = {"codex": "codex-cli 0.180.0", "claude": "2.1.353 (Claude Code)"}
    drafts = delivery(repo)
    reviews = [{"draft": draft["id"], "commit": draft["tip"], "verdict": "PASS", "checks": {"suite": "PASS"}}
               for draft in drafts if draft["status"] == "open"]
    platforms = [{"system": system, "machine": machine, "run": RUN, "commit": commit, "results": {"status": "ok"}}
                 for system, machine in [("Darwin", "arm64"), ("Linux", "x86_64")]]
    expected: dict[str, Any] = {
        "run": RUN, "stage": "final", "checkout": str(repo), "capture_checkout": str(repo),
        "commit": commit, "files": files, "versions": versions,
        "worker": {key: deepcopy(worker[key]) for key in ("run", "cwd", "helper", "stdin")},
        "platforms": platforms, "drafts": drafts, "mode": "merge",
        "tasks": [{"id": task, "needs": needs, "status": status} for task, needs, status in [
            ("1", [], "Done"), ("2", ["1"], "Done"), ("3", ["2"], "Done"), ("4", ["3"], "Done"),
            ("5", ["4"], "Done"), ("6", ["5"], "Done"), ("7", ["6"], "Pending"),
            ("8", ["6"], "Pending"), ("19", ["6"], "Pending"),
        ]],
        "order": [{"before": "1", "after": "2", "tip": drafts[0]["tip"]}],
        "master": git("rev-parse", "origin/master", repo=repo),
        "authority": {"run": RUN, "commit": commit, "scope": "verify-final"},
        "reviews": reviews,
        "settings": {"files": {}, "absent": ["/etc/codex/hooks.json"]},
    }
    observed = deepcopy(expected)
    approved = discovery_records(tmp_path=tmp_path, worker=worker, versions=versions)
    expected["discovery"] = discovery_approvals(root=tmp_path, plan=expected, probes=approved)
    observed["worker"] = worker
    observed["discovery"] = discovery_records(tmp_path=tmp_path, worker=worker, versions=versions)
    for platform in observed["platforms"]:
        platform.update(start_ns=110000, stop_ns=180000)
    return expected, observed


@pytest.fixture(scope="session")
def seed(tmp_path_factory):
    repo = tmp_path_factory.mktemp("delivery") / "seed"
    seed_checkout(repo)
    return repo


def snapshot(root):
    return {str(path.relative_to(root)): (path.stat().st_mtime_ns, path.read_bytes())
            for path in root.rglob("*") if path.is_file()}


class Comparison:
    def __init__(self, *, tmp_path, seed):
        self.root = tmp_path.resolve()
        self.expected, self.observed = records(self.root, seed=seed)
        self.repo = Path(self.expected["checkout"])
        self.queue = self.root / "queue.json"
        self.queue.write_text('{"310":"Pending","791":"Done"}')
        self.settings = self.root / "home" / ".claude" / "settings.json"
        self.settings.parent.mkdir(exist_ok=True)
        self.settings.write_text('{"language":"en"}')
        self.env = support.isolated_env(self.root)

    def check(self, raw=None):
        expected = self.root / "expected.json"
        observed = self.root / "observed.json"
        expected.write_text(json.dumps(self.expected))
        observed.write_text(json.dumps(self.observed) if raw is None else raw)
        return self.invoke(expected, observed)

    def invoke(self, *args):
        before = snapshot(self.root)
        result = subprocess.run(
            [sys.executable, SCRIPT, *args], capture_output=True, text=True,
            cwd=self.root, env=self.env, stdin=subprocess.DEVNULL, timeout=15,
        )
        assert snapshot(self.root) == before
        return result

    @contextmanager
    def match(self, result=None):
        if result is None:
            result = self.check()
        report = json.loads(result.stdout or "{}")
        assert isinstance(report, dict), result.stdout
        yield report
        assert result.stdout, result.stderr
        assert result.returncode == 0, result.stderr
        assert report["stage"] == self.expected["stage"]
        assert report["commit"] == self.expected["commit"]
        assert report["release"] is False

    def hold(self, reason, *, raw=None):
        result = self.check(raw)
        assert reason in result.stderr.lower()
        assert result.returncode == 1, (result.stdout, result.stderr)
        assert "Traceback" not in result.stderr
        assert result.stdout == ""


@pytest.fixture
def candidate(*, tmp_path, seed):
    return Comparison(tmp_path=tmp_path, seed=seed)


def replay_capture(candidate):
    host = "/Users/casey/projects/draft-4"
    expected, observed = candidate.expected, candidate.observed
    for record in (expected, observed):
        record["capture_checkout"] = host
        record["worker"] = json.loads(json.dumps(record["worker"]).replace(str(candidate.repo), host))
    approved = discovery_records(tmp_path=candidate.root, worker=observed["worker"], versions=expected["versions"])
    approved[CODEX]["stdout"].insert(1, {
        "method": "remoteControl/status/changed", "emittedAtMs": 1798482086262,
        "params": {"status": "disabled", "serverName": "fixture", "installationId": "local", "environmentId": None},
    })
    expected["discovery"] = discovery_approvals(root=candidate.root, plan=expected, probes=approved)
    observed["discovery"] = deepcopy(approved)
    worker = observed["worker"]
    delivery_dir = Path(worker["cwd"]) / ".git" / f"delivery-{RUN}"
    worker["audit"].extend([
        {"event": "os.mkdir", "path": str(delivery_dir)},
        {"event": "open", "path": str(delivery_dir / "coordinator.lock"), "mode": None, "flags": 16777985},
    ])


@pytest.mark.parametrize("source", ["local", "host-capture"])
def test_reports_a_rehearsal_without_releasing_work_or_changing_the_queue(*, candidate, source):
    for record in (candidate.expected, candidate.observed):
        record["stage"] = "rehearsal"
        record["authority"]["scope"] = "rehearse"
        record["platforms"].pop()
        record["tasks"][5]["status"] = "Pending"
    for receipt in candidate.expected["discovery"].values():
        receipt["stage"] = "rehearsal"
    if source == "host-capture":
        replay_capture(candidate)
        for record in (candidate.expected, candidate.observed):
            record["reviews"].clear()
        for number in ("1", "2", "3", "4"):
            git("update-ref", "-d", f"refs/remotes/origin/draft-{number}", repo=candidate.repo)
    with candidate.match() as report:
        assert report.get("stage") == "rehearsal"
        assert report["ready"] == []


def test_matches_the_final_draft_to_both_platform_runs_and_its_review_records(candidate):
    with candidate.match() as report:
        assert sorted(report.get("platforms", [])) == ["Darwin", "Linux"]
        assert report["reviewed"] == [draft["tip"] for draft in candidate.expected["drafts"][:4]]


def test_checks_all_four_codex_skills_against_their_pinned_files(candidate):
    files = candidate.expected["files"]
    with candidate.match() as report:
        assert report.get("codex") == {
            name: files[str(candidate.repo / ROOT / "skills" / name / "SKILL.md")]["sha256"] for name in SKILLS
        }


def test_confirms_hidden_claude_skills_separately_from_visible_commands(candidate):
    with candidate.match() as report:
        assert sorted(report.get("claude", {}).get("visible", [])) == ["git-worktrees", "implement"]
        assert sorted(report["claude"]["hidden"]) == ["dispatch-and-verify-agent", "swarm"]
        assert report["claude"]["counts"] == {"claude-none": 0, "claude-swarm": 1, "claude-dispatch": 1, CLAUDE: 4}


@pytest.mark.parametrize("defect", ["none", "host-capture", "run", "commit", "read", "digest", "resolved", "call",
                                    "result", "compile", "exec", "interval", "request", "unapproved", "outside-lock"])
def test_matches_the_workers_actual_reads_resolved_helper_paths_calls_and_results_to_the_approved_run_and_revision(
    *, candidate, defect,
):
    if defect in ("host-capture", "outside-lock"):
        replay_capture(candidate)
    if defect == "outside-lock":
        candidate.observed["worker"]["audit"][-1]["path"] = str(candidate.queue)
        return candidate.hold("worker")
    if defect not in ("none", "host-capture"):
        corrupt_worker(candidate=candidate, defect=defect)
        return candidate.hold("worker")
    capture = Path(candidate.expected["capture_checkout"])
    with candidate.match() as report:
        assert report.get("worker", {}).get("run") == RUN
        assert report["worker"]["commit"] == candidate.expected["commit"]
        assert sorted(report["worker"]["reads"]) == sorted(str(capture / ROOT / "skills" / name / "SKILL.md") for name in SKILLS)
        assert report["worker"]["executed"] == [str(capture / ROOT / relative) for relative in HELPERS]
        assert report["worker"]["helper"] == candidate.expected["worker"]["helper"]


@pytest.mark.parametrize("defect", ["missing", "duplicate", "malformed", "conflict", "run", "duplicate-key",
                                    "unexpected", "blank", "wrong-type", "short-id", "unsafe-destination"])
def test_rejects_missing_duplicate_malformed_or_conflicting_records_and_mismatched_run_identities(*, candidate, defect):
    observed = candidate.observed
    if defect == "missing":
        del observed["tasks"]
        return candidate.hold("tasks")
    if defect == "duplicate":
        observed["tasks"].append(observed["tasks"][0])
        return candidate.hold("tasks")
    if defect == "malformed":
        return candidate.hold("json", raw='{"run":')
    if defect == "conflict":
        observed["reviews"].append({**observed["reviews"][0], "verdict": "FAIL"})
        return candidate.hold("review")
    if defect == "duplicate-key":
        return candidate.hold("duplicate", raw='{"run": "older", ' + json.dumps(observed)[1:])
    if defect == "unexpected":
        observed["override"] = {"release": True}
        return candidate.hold("override")
    if defect == "wrong-type":
        observed["platforms"][0]["start_ns"] = True
        return candidate.hold("platform")
    if defect == "short-id":
        observed["commit"] = observed["commit"][:8]
        return candidate.hold("commit")
    if defect == "unsafe-destination":
        observed["checkout"] = "https://example.invalid/checkout"
        return candidate.hold("checkout")
    observed["run"] = " " if defect == "blank" else "worker-orchard"
    candidate.hold("run")


@pytest.mark.parametrize("defect,reason", [
    ("dirty", "clean"), ("untracked", "clean"), ("local", "tip"), ("remote", "tip"),
    ("master", "master"), ("missing", "authority"), ("scope", "authority"), ("stale", "review"),
    ("failed", "review"), ("unchecked", "review"), ("partial", "review"),
])
def test_rejects_dirty_candidates_changed_tips_missing_authority_and_stale_or_failed_reviews(*, candidate, defect, reason):
    observed = candidate.observed
    if defect in ("dirty", "untracked"):
        (candidate.repo / ("change-2" if defect == "dirty" else "untracked")).write_text("local edit")
    elif defect in ("local", "remote", "master"):
        ref = {"local": "heads/draft-2", "remote": "remotes/origin/draft-2", "master": "remotes/origin/master"}
        git("update-ref", "refs/" + ref[defect], "draft-1", repo=candidate.repo)
    elif defect == "missing":
        del observed["authority"]
    elif defect == "scope":
        observed["authority"]["scope"] = "rehearse"
    elif defect == "stale":
        observed["reviews"][-1]["commit"] = observed["drafts"][2]["tip"]
    elif defect == "failed":
        observed["reviews"][-1]["verdict"] = "FAIL"
    elif defect == "unchecked":
        observed["reviews"][1]["checks"]["suite"] = "FAIL"
    else:
        observed["reviews"].pop(2)
    candidate.hold(reason)


@pytest.mark.parametrize("defect", ["Linux", "Darwin", "duplicate", "stage", "commit", "outcome", "interval"])
def test_rejects_a_missing_platform_or_a_rehearsal_presented_as_final_verification(*, candidate, defect):
    platforms = candidate.observed["platforms"]
    if defect == "stage":
        candidate.observed["stage"] = "rehearsal"
        return candidate.hold("stage")
    if defect in ("Darwin", "Linux"):
        platforms[:] = [platform for platform in platforms if platform["system"] != defect]
    elif defect == "duplicate":
        platforms[1] = deepcopy(platforms[0])
    elif defect == "commit":
        platforms[0]["commit"] = candidate.observed["drafts"][2]["tip"]
    elif defect == "outcome":
        platforms[1]["results"]["status"] = "hold"
    else:
        platforms[0]["stop_ns"] = platforms[0]["start_ns"]
    candidate.hold("platform")


@pytest.mark.parametrize("defect", ["duplicate", "disabled", "missing", "redirected", "changed", "digest",
                                    "unlisted", "symlink", "extra"])
def test_rejects_duplicate_disabled_missing_or_redirected_skills_and_changed_contents(*, candidate, defect):
    codex = candidate.observed["discovery"][CODEX]
    skills = codex["stdout"][1]["result"]["data"][0]["skills"]
    skill = skills[-1]
    pinned = Path(skill["path"])
    if defect == "duplicate":
        skills.append(skill.copy())
    elif defect == "disabled":
        skill["enabled"] = False
    elif defect == "missing":
        skills.pop()
    elif defect == "redirected":
        skill["path"] = str(candidate.root / "other" / "SKILL.md")
    elif defect == "changed":
        pinned.write_text("Changed after capture")
        return candidate.hold("file")
    elif defect == "digest":
        codex["input"]["selected"][skill["name"]]["sha256"] = "f" * 64
    elif defect == "unlisted":
        del candidate.expected["files"][str(pinned)]
        return candidate.hold("file")
    elif defect == "symlink":
        copy = candidate.root / "copy.md"
        pinned.rename(copy)
        pinned.symlink_to(copy)
        return candidate.hold("file")
    else:
        skills.append({**skill, "name": "unexpected"})
    candidate.hold("codex")


@pytest.mark.parametrize("defect", ["swarm", "dispatch-and-verify-agent", "duplicate", "missing", "unexpected",
                                    "count", "managed", "empty-log", "conflict", "control", "source"])
def test_rejects_unexpected_claude_commands_wrong_user_counts_and_missing_diagnostics(*, candidate, defect):
    probes = candidate.observed["discovery"]
    probe = probes[CLAUDE]
    control = probe["stdout"][0]["response"]
    commands = control["response"]["commands"]
    if defect in ("swarm", "dispatch-and-verify-agent", "unexpected"):
        commands.append({"name": defect, "source": "user"})
    elif defect == "duplicate":
        commands.append(commands[-1])
    elif defect == "missing":
        commands.pop()
    elif defect == "count":
        single = probes["claude-swarm"]
        single["debug"] = single["debug"].replace("user: 1", "user: 0")
    elif defect == "managed":
        probe["debug"] = probe["debug"].replace("managed: 0", "managed: 1")
    elif defect == "empty-log":
        probes["claude-dispatch"]["debug"] = ""
    elif defect == "conflict":
        probe["debug"] += probes["claude-none"]["debug"]
    elif defect == "control":
        control["request_id"] = "different-request"
    else:
        commands[-1]["source"] = "project"
    candidate.hold("claude")


@pytest.mark.parametrize("defect", ["exit", "discovery", "timeout", "stderr", "hooks", "reload", "debug", "settings"])
def test_holds_on_client_failure_discovery_errors_or_timeout_without_changing_installed_settings(*, candidate, defect):
    probes = candidate.observed["discovery"]
    codex = probes[CODEX]
    if defect == "exit":
        probes[CLAUDE]["exit"]["exit"] = 1
    elif defect == "discovery":
        codex["stdout"][1]["result"]["data"][0]["errors"].append({"message": "cannot read skill"})
    elif defect == "timeout":
        codex["exit"]["exit"] = 124
    elif defect == "stderr":
        codex["stderr"] = "ERROR failed to read effective configuration"
    elif defect == "hooks":
        codex["stdout"][2]["result"]["data"][0]["hooks"] = [{"name": "unapproved"}]
    elif defect == "reload":
        codex["input"]["requests"][2]["params"]["forceReload"] = False
    elif defect == "debug":
        probes[CLAUDE]["debug"] += "[ERROR] Could not load skill\n"
    else:
        candidate.observed["settings"]["files"]["/etc/codex/hooks.json"] = {"sha256": "a" * 64}
        return candidate.hold("settings")
    candidate.hold("claude" if defect in ("exit", "debug") else "codex")


@pytest.mark.parametrize("defect", ["rollback", "drift"])
def test_withdraws_the_prior_result_after_rollback_or_drift_without_replaying_completed_work(*, candidate, defect):
    earlier = candidate.check()
    if defect == "rollback":
        candidate.observed["authority"]["scope"] = "rollback"
        candidate.hold("authority")
    else:
        git("update-ref", "refs/remotes/origin/draft-4", "draft-3", repo=candidate.repo)
        candidate.hold("tip")
    with candidate.match(earlier) as report:
        assert report.get("commit") == candidate.observed["commit"]


def test_holds_without_queue_writes_when_discovery_succeeds_but_the_worker_record_is_missing(candidate):
    del candidate.observed["worker"]
    candidate.hold("worker")


def test_holds_without_queue_writes_when_the_worker_uses_an_installed_helper_instead_of_the_pinned_copy(candidate):
    pinned = candidate.repo / ROOT / "skills/implement/scripts/check-pr-dependencies-ready.py"
    installed = candidate.root / "home" / ".claude" / "skills" / "implement" / "scripts" / pinned.name
    installed.parent.mkdir(parents=True)
    shutil.copyfile(pinned, installed)
    for event in candidate.observed["worker"]["audit"]:
        if event.get("path") == str(pinned):
            event["path"] = str(installed)
    candidate.hold("worker")


def corrupt_worker(*, candidate, defect):
    worker = candidate.observed["worker"]
    if defect == "run":
        worker["run"] = "worker-orchard"
    elif defect == "commit":
        worker["commit"] = candidate.observed["drafts"][2]["tip"]
    elif defect == "read":
        worker["audit"].pop(1)
    elif defect == "digest":
        worker["skills"]["swarm"]["sha256"] = "0" * 64
    elif defect == "resolved":
        worker["skills"]["implement"]["resolved"] = "/installed/implement/SKILL.md"
    elif defect == "call":
        worker["helper"]["argv"][-1] = "start"
    elif defect == "result":
        worker["helper"]["stdout"] = '{"status":"ok","started":["7"],"held":[],"prs":{}}'
    elif defect == "compile":
        next(event for event in worker["audit"] if event["event"] == "compile")["sha256"] = "0" * 64
    elif defect == "exec":
        worker["audit"].remove(next(event for event in worker["audit"] if event["event"] == "exec"))
    elif defect == "interval":
        worker["stop_ns"] = worker["start_ns"]
    elif defect == "request":
        worker["stdin"] = '{"event":{"action":"start"}}'
    else:
        worker["audit"][-1]["argv"] = ["touch", str(candidate.root / "unexpected")]


def test_keeps_the_first_draft_out_of_the_second_drafts_ancestry_requirements(candidate):
    with candidate.match() as report:
        assert report.get("bases", {}).get("2") == "master"
        assert report["parents"]["2"] == []
        assert report["order"] == [{"before": "1", "after": "2", "tip": git("rev-parse", "draft-1", repo=candidate.repo)}]


def test_retains_the_fourth_draft_as_the_base_for_each_immediate_child(candidate):
    with candidate.match() as report:
        bases = report.get("bases", {})
        assert {child: bases.get(child) for child in CHILDREN} == {"5": "draft-4", "6": "draft-4", "17": "draft-4"}
        assert {child: report["base_tips"][child] for child in CHILDREN} == dict.fromkeys(CHILDREN, candidate.expected["commit"])
        assert report["layers"] == {"1": 1, "2": 1, "3": 2, "4": 3, "5": 4, "6": 4, "17": 4}


def start_child(candidate):
    git("switch", "-qc", "draft-5", "draft-4", repo=candidate.repo)
    (candidate.repo / "change-5").write_text("Reviewed child")
    git("add", "change-5", repo=candidate.repo)
    git("commit", "-qm", "Reviewed child", repo=candidate.repo)
    tip = git("rev-parse", "HEAD", repo=candidate.repo)
    git("switch", "-q", "draft-4", repo=candidate.repo)
    git("update-ref", "refs/remotes/origin/draft-5", tip, repo=candidate.repo)
    for record in (candidate.expected, candidate.observed):
        record["drafts"][4].update(status="open", tip=tip)
        record["tasks"][6]["status"] = "Done"
        record["reviews"].append({"draft": "5", "commit": tip, "verdict": "PASS", "checks": {"suite": "PASS"}})
    return tip


def test_blocks_a_fifth_layer_on_its_own_chain_while_another_chain_advances(candidate):
    tip = start_child(candidate)
    for record in (candidate.expected, candidate.observed):
        record["tasks"].append({"id": "13", "needs": ["7"], "status": "Pending"})
        record["drafts"].append({
            "id": "11", "branch": "draft-11", "tip": None, "base": "draft-5", "base_tip": tip,
            "status": "pending", "parents": ["5"], "gates": [], "tasks": ["13"],
        })
    with candidate.match() as report:
        assert report.get("held") == ["11"]
        assert report["ready"] == ["6", "17"]


@pytest.mark.parametrize("defect", ["order", "cycle", "missing", "base", "base-tip", "mode", "gate",
                                    "ancestry", "tasks", "status", "count", "identity", "parent-order"])
def test_rejects_reordered_cyclic_or_incomplete_dependencies_and_mismatched_draft_bases(*, candidate, defect):
    observed = candidate.observed
    drafts = observed["drafts"]
    if defect in ("tasks", "status", "count", "mode"):
        return reject_plan_change(candidate=candidate, defect=defect)
    if defect == "order":
        drafts[1], drafts[2] = drafts[2], drafts[1]
    elif defect == "cycle":
        drafts[1]["parents"] = ["4"]
    elif defect == "missing":
        drafts[2]["parents"] = []
    elif defect == "base":
        drafts[-1]["base"] = "master"
    elif defect == "base-tip":
        drafts[-2]["base_tip"] = drafts[2]["tip"]
    elif defect == "gate":
        drafts[4]["gates"] = []
    elif defect == "ancestry":
        drafts[1]["parents"] = ["1"]
    elif defect == "identity":
        drafts[-1]["tasks"] = ["7"]
    else:
        for record in (candidate.expected, observed):
            record["tasks"].append({"id": "20", "needs": ["8", "19"], "status": "Pending"})
            record["drafts"].append({
                "id": "18", "branch": "draft-18", "tip": None, "base": "draft-6", "base_tip": None,
                "status": "pending", "parents": ["6", "17"], "gates": [], "tasks": ["20"],
            })
        drafts[-1]["parents"].reverse()
    candidate.hold("draft")


def reject_plan_change(*, candidate, defect):
    observed = candidate.observed
    if defect == "mode":
        observed["mode"] = "native"
        return candidate.hold("mode")
    if defect == "count":
        observed["order"].clear()
        return candidate.hold("order")
    if defect == "tasks":
        observed["tasks"][4]["needs"] = []
    else:
        observed["tasks"][4]["status"] = "Pending"
    candidate.hold("tasks")


@pytest.mark.parametrize("condition", ["deleted", "squashed", "unrelated-tree", "landed"])
def test_requires_proof_of_integration_before_dropping_a_deleted_or_squashed_parent(*, candidate, condition):
    prepare_squash(candidate, condition)
    if condition == "landed":
        with candidate.match() as report:
            assert report.get("bases", {}).get("3") == "master"
    elif condition == "deleted":
        candidate.hold("tip")
    else:
        candidate.hold("integration")


def prepare_squash(candidate, condition):
    repo = candidate.repo
    parent = candidate.expected["drafts"][1]
    git("update-ref", "-d", "refs/heads/draft-2", repo=repo)
    git("update-ref", "-d", "refs/remotes/origin/draft-2", repo=repo)
    if condition == "deleted":
        return
    tree = git("rev-parse", "draft-1^{tree}" if condition == "unrelated-tree" else parent["tip"] + "^{tree}", repo=repo)
    landed = git("commit-tree", tree, "-p", "master", "-m", "Squash rename", repo=repo)
    git("update-ref", "refs/remotes/origin/master", landed, repo=repo)
    for record in (candidate.expected, candidate.observed):
        record["master"] = landed
        record["drafts"][1]["status"] = "squashed"
        record["drafts"][2].update(base="master", base_tip=landed)
        if condition != "squashed":
            record["integrations"] = [{"draft": "2", "tip": parent["tip"], "landed": landed, "tree": tree}]


def merge_roots(repo, defect):
    git("switch", "-q", "--detach", "master", repo=repo)
    git("merge", "-q", "--no-ff", "-m", "Land first draft", "draft-1", repo=repo)
    first = git("rev-parse", "HEAD", repo=repo)
    git("merge", "-q", "--no-ff", "-m", "Land second draft", "draft-2", repo=repo)
    second = git("rev-parse", "HEAD", repo=repo)
    tree = git("rev-parse", "HEAD^{tree}", repo=repo)
    if defect == "wrong first parent":
        intervening = git("commit-tree", f"{first}^{{tree}}", "-p", first, "-m", "Intervening commit", repo=repo)
        second = git("commit-tree", tree, "-p", intervening, "-p", "draft-2", "-m", "Land after interruption", repo=repo)
    if defect == "wrong second parent":
        other = git("commit-tree", tree, "-p", "draft-2", "-m", "Unreviewed follow-up", repo=repo)
        second = git("commit-tree", tree, "-p", first, "-p", other, "-m", "Land follow-up", repo=repo)
    if defect == "octopus merge":
        extra = git("commit-tree", tree, "-p", "master", "-m", "Extra branch", repo=repo)
        second = git("commit-tree", tree, "-p", first, "-p", "draft-2", "-p", extra, "-m", "Octopus merge", repo=repo)
    if defect == "changed contents":
        (repo / "change-2").write_text("Unreviewed change")
        git("commit", "--amend", "-qam", "Change the reviewed contents", repo=repo)
        second = git("rev-parse", "HEAD", repo=repo)
    git("update-ref", "refs/remotes/origin/master", second, repo=repo)
    if defect == "outside master":
        second = git("commit-tree", tree, "-p", first, "-p", "draft-2", "-m", "Other landing", repo=repo)
    return first, second


def merged_candidate(*, tmp_path, seed, defect=None):
    repo = tmp_path / "history"
    shutil.copytree(seed, repo)
    first, second = merge_roots(repo, defect)
    master = git("rev-parse", "origin/master", repo=repo)
    if defect != "stale third draft":
        fourth_base = master if defect == "missing reviewed third tip" else "draft-3"
        for branch, base in (("draft-3", master), ("draft-4", fourth_base)):
            git("switch", "-q", branch, repo=repo)
            git("merge", "-q", "--no-ff", "-m", f"Refresh {branch}", base, repo=repo)
            git("update-ref", f"refs/remotes/origin/{branch}", "HEAD", repo=repo)
    else:
        git("switch", "-q", "draft-4", repo=repo)
    candidate = Comparison(tmp_path=tmp_path, seed=repo)
    proofs = []
    for draft, landed in zip(candidate.expected["drafts"][:2], (first, second), strict=True):
        tree = git("rev-parse", f"{landed}^{{tree}}", repo=repo)
        proofs.append({"draft": draft["id"], "tip": draft["tip"], "landed": landed, "tree": tree})
        git("update-ref", "-d", f"refs/heads/{draft['branch']}", repo=candidate.repo)
        git("update-ref", "-d", f"refs/remotes/origin/{draft['branch']}", repo=candidate.repo)
    for record in (candidate.expected, candidate.observed):
        record["integrations"] = deepcopy(proofs)
        for draft in record["drafts"][:2]:
            draft["status"] = "merged"
        record["drafts"][2].update(base="master", base_tip=master)
    return candidate


class ReleaseGate(NamedTuple):
    status: str
    ready: list[str]
    held: list[str]


@pytest.fixture(params=[
    ReleaseGate("Done", list(CHILDREN), []),
    ReleaseGate("Pending", [], list(CHILDREN)),
], ids=["Done-ready0-held0", "Pending-ready1-held1"])
def release_gate(request):
    return request.param


class TestMergedDelivery:
    def test_reports_both_landings_and_resumes_the_reviewed_stack_on_current_master(self, tmp_path, seed):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed)
        root = git("rev-parse", "master", repo=candidate.repo)
        third, fourth = candidate.expected["drafts"][2:4]
        tree = git("rev-parse", "draft-4^{tree}", repo=candidate.repo)
        for record in (candidate.expected, candidate.observed):
            record["resume"] = {"draft": "4", "original": third["tip"], "head": fourth["tip"], "tree": tree}
        result = candidate.check()
        assert result.returncode == 0, result.stderr
        with candidate.match(result) as report:
            assert report["integrations"] == candidate.expected["integrations"]
            assert report["reviewed"] == [draft["tip"] for draft in candidate.expected["drafts"][:4]]
            assert report["base_tips"] == {"1": root, "2": root, "3": candidate.expected["master"], "4": third["tip"],
                                           **dict.fromkeys(CHILDREN, fourth["tip"])}
            assert report["bases"]["3"] == "master"
            assert report["resume"] == {"draft": "4", "original": third["tip"], "head": fourth["tip"]}
            assert report["merges"] == []

    def test_counts_only_open_layers_and_waits_for_the_release_gate(self, tmp_path, seed, release_gate):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed)
        for record in (candidate.expected, candidate.observed):
            record["tasks"][5]["status"] = release_gate.status
        result = candidate.check()
        assert result.returncode == 0, result.stderr
        with candidate.match(result) as report:
            assert report["layers"] == {"1": 0, "2": 0, "3": 1, "4": 2, "5": 3, "6": 3, "17": 3}
            assert report["ready"] == release_gate.ready
            assert report["held"] == release_gate.held

    @pytest.mark.parametrize(("defect", "reason"), [
        ("outside master", "integration ancestry"),
        ("wrong first parent", "first parent"),
        ("wrong second parent", "second parent"),
        ("octopus merge", "exactly two parents"),
        ("changed contents", "integration changes"),
        ("stale third draft", "draft ancestry"),
    ])
    def test_holds_matching_records_when_git_disproves_delivery(self, tmp_path, seed, defect, reason):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed, defect=defect)
        candidate.hold(reason)

    @pytest.mark.parametrize(("defect", "reason"), [
        ("mismatched tree", "integration tree"),
        ("stale root", "original base"),
        ("abbreviated landing", "full landed"),
    ])
    def test_holds_matching_records_with_incorrect_merge_evidence(self, tmp_path, seed, defect, reason):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed)
        for record in (candidate.expected, candidate.observed):
            first, second = record["integrations"]
            if defect == "mismatched tree":
                second["tree"] = first["tree"]
            elif defect == "stale root":
                record["drafts"][1]["base_tip"] = first["landed"]
            else:
                second["landed"] = second["landed"][:12]
        candidate.hold(reason)

    def test_counts_a_squashed_parent_as_zero_open_layers(self, candidate):
        prepare_squash(candidate, "landed")
        result = candidate.check()
        assert result.returncode == 0, result.stderr
        with candidate.match(result) as report:
            assert report["layers"]["2"] == 0


def land_third_draft(candidate, defect=None):
    repo = candidate.repo
    third, fourth = candidate.expected["drafts"][2:4]
    second = candidate.expected["master"]
    tree = git("rev-parse", "draft-3^{tree}", repo=repo)
    parent = third["tip"]
    if defect == "changed contents":
        tree = git("rev-parse", "draft-4^{tree}", repo=repo)
    if defect == "wrong second parent":
        parent = git("commit-tree", tree, "-p", parent, "-m", "Unreviewed follow-up", repo=repo)
    landed = git("commit-tree", tree, "-p", second, "-p", parent, "-m", "Land third draft", repo=repo)
    git("update-ref", "refs/remotes/origin/master", landed, repo=repo)
    git("update-ref", "-d", "refs/heads/draft-3", repo=repo)
    git("update-ref", "-d", "refs/remotes/origin/draft-3", repo=repo)
    fourth_tree = git("rev-parse", "draft-4^{tree}", repo=repo)
    for record in (candidate.expected, candidate.observed):
        record["master"] = landed
        record["integrations"].append({"draft": "3", "tip": third["tip"], "landed": landed, "tree": tree})
        record["drafts"][2]["status"] = "merged"
        record["drafts"][3].update(base="master", base_tip=landed)
        record["resume"] = {"draft": "4", "original": third["tip"], "head": fourth["tip"], "tree": fourth_tree}


class TestLandedThirdDraft:
    def test_resumes_the_fourth_draft_without_replaying_merges_and_gates_its_children(self, tmp_path, seed, release_gate):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed)
        second = candidate.expected["master"]
        third, fourth = candidate.expected["drafts"][2:4]
        land_third_draft(candidate)
        for record in (candidate.expected, candidate.observed):
            record["tasks"][5]["status"] = release_gate.status
        result = candidate.check()
        assert result.returncode == 0, result.stderr
        with candidate.match(result) as report:
            assert report["integrations"] == candidate.expected["integrations"]
            assert report["reviewed"] == [draft["tip"] for draft in candidate.expected["drafts"][:4]]
            assert report["bases"]["3"] == report["bases"]["4"] == "master"
            assert report["base_tips"]["3"] == second
            assert report["base_tips"]["4"] == candidate.expected["master"]
            assert {child: report["base_tips"][child] for child in CHILDREN} == dict.fromkeys(CHILDREN, fourth["tip"])
            assert report["resume"] == {"draft": "4", "original": third["tip"], "head": fourth["tip"]}
            assert report["merges"] == []
            assert report["layers"] == {"1": 0, "2": 0, "3": 0, "4": 1, "5": 2, "6": 2, "17": 2}
            assert report["ready"] == release_gate.ready
            assert report["held"] == release_gate.held

    @pytest.mark.parametrize(("defect", "reason"), [
        ("changed contents", "integration changes"),
        ("wrong second parent", "second parent"),
    ])
    def test_rejects_a_landing_that_differs_from_the_reviewed_third_draft(self, tmp_path, seed, defect, reason):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed)
        land_third_draft(candidate, defect)
        candidate.hold(reason)

    def test_rejects_a_false_historical_base_for_the_third_draft(self, tmp_path, seed):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed)
        land_third_draft(candidate)
        for record in (candidate.expected, candidate.observed):
            record["drafts"][2]["base_tip"] = record["integrations"][0]["landed"]
        candidate.hold("original base")

    def test_rejects_replacing_the_original_resume_tip_with_current_master(self, tmp_path, seed):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed)
        land_third_draft(candidate)
        for record in (candidate.expected, candidate.observed):
            record["resume"]["original"] = record["master"]
        candidate.hold("resume base")

    def test_rejects_a_fourth_draft_missing_the_reviewed_third_tip(self, tmp_path, seed):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed, defect="missing reviewed third tip")
        land_third_draft(candidate)
        candidate.hold("draft ancestry")

    def test_rejects_resuming_when_a_later_master_commit_changes_the_fourth_drafts_patch(self, tmp_path, seed):
        candidate = merged_candidate(tmp_path=tmp_path, seed=seed)
        land_third_draft(candidate)
        tree = git("rev-parse", "draft-4^{tree}", repo=candidate.repo)
        master = git("commit-tree", tree, "-p", candidate.expected["master"], "-m", "Apply fourth draft changes", repo=candidate.repo)
        git("update-ref", "refs/remotes/origin/master", master, repo=candidate.repo)
        for record in (candidate.expected, candidate.observed):
            record["master"] = master
            record["drafts"][3]["base_tip"] = master
        candidate.hold("resume changes")


@pytest.mark.parametrize("change", ["none", "base", "diff", "ancestry"])
def test_resumes_on_the_verified_original_base_without_replaying_merges(*, candidate, change):
    tip = start_child(candidate)
    base = candidate.expected["commit"]
    tree = git("rev-parse", "draft-5^{tree}", repo=candidate.repo)
    for record in (candidate.expected, candidate.observed):
        record["resume"] = {"draft": "5", "original": base, "head": tip, "tree": tree}
    if change == "none":
        with candidate.match() as report:
            assert report.get("resume") == {"draft": "5", "original": base, "head": tip}
            assert report["merges"] == []
            assert git("rev-parse", "draft-5", repo=candidate.repo) == tip
    else:
        field = {"base": "original", "diff": "tree", "ancestry": "head"}[change]
        candidate.observed["resume"][field] = candidate.observed["drafts"][0]["tip"]
        candidate.hold("resume")


def hold_discovery(*, candidate, label, field):
    with pytest.raises(ValueError, match=label) as failure:
        discovery_checks.compare_approvals(plan=candidate.expected, probes=candidate.observed["discovery"])
    diagnostic = str(failure.value).lower()
    assert "discovery" in diagnostic and field in diagnostic, (label, field, diagnostic)
    result = candidate.check()
    reason = result.stderr.lower()
    assert label in reason and field in reason and "discovery" in reason, (label, field, reason)
    assert result.returncode == 1 and result.stdout == ""
    assert "traceback" not in reason


def remove_middle_drafts(*, plan, missing):
    plan["drafts"] = [draft for draft in plan["drafts"] if draft["id"] not in missing]
    plan["reviews"] = [review for review in plan["reviews"] if review["draft"] not in missing]
    for draft in plan["drafts"]:
        if missing.intersection(draft["parents"]):
            draft.update(parents=[], base="master", base_tip=plan["master"])


def invalid_delivery(*, plan, defect):
    if defect == "pending-cycle":
        plan["tasks"][6]["needs"].append("8")
        plan["tasks"][7]["needs"].append("7")
    elif defect == "unknown-task":
        plan["drafts"][4]["tasks"] = ["999"]
    elif defect.startswith("missing-"):
        remove_middle_drafts(plan=plan, missing=set(defect.split("-")[1:]))
    else:
        number, status = defect.split("-")
        plan["tasks"][5]["status"] = status
        child = next(draft for draft in plan["drafts"] if draft["id"] == number)
        child["gates"] = []


def check_worker_capture(candidate):
    plan = candidate.expected
    return worker_checks.compare_worker(plan=plan, worker=candidate.observed["worker"], pins=worker_checks.pinned_files(plan))


def change_helper_loads(*, audit, change):
    first = next(index for index, event in enumerate(audit) if event["event"] == "compile")
    if change == "replay":
        audit[first + 2:first + 2] = deepcopy(audit[first:first + 2])
    elif change == "repeat-with-reads":
        audit[first + 2:first + 2] = deepcopy(audit[len(SKILLS):first + 2])
    elif change in ("compile", "exec"):
        audit.insert(first + 2, deepcopy(audit[first if change == "compile" else first + 1]))
    else:
        last = max(index for index, event in enumerate(audit) if event["event"] == "compile"
                   and Path(event["path"]).name == change)
        del audit[last:last + 2]


@pytest.mark.parametrize("event", ["compile", "exec"])
def test_rejects_an_unpaired_worker_event(*, candidate, event):
    replay_capture(candidate)
    change_helper_loads(audit=candidate.observed["worker"]["audit"], change=event)
    with pytest.raises(ValueError, match="worker"):
        check_worker_capture(candidate)


class TestDeliveryPrerequisites:
    @pytest.mark.parametrize("dependency,task", [
        ("1", "2"), ("2", "3"), ("3", "4"), ("4", "5"), ("5", "6"),
        ("6", "7"), ("6", "8"), ("6", "19"),
    ])
    def test_rejects_a_missing_required_task_dependency_even_in_matching_records(self, *, candidate, dependency, task):
        for record in (candidate.expected, candidate.observed):
            dependent = next(row for row in record["tasks"] if row["id"] == task)
            dependent["needs"].remove(dependency)
        candidate.hold("task")

    def test_requires_the_count_before_the_second_draft_without_requiring_shared_ancestry(self, candidate):
        for record in (candidate.expected, candidate.observed):
            record["drafts"][0].update(status="pending", tip=None)
            record["tasks"][1]["status"] = "Pending"
            record["tasks"][2]["needs"] = []
            record["order"][0]["tip"] = None
            record["reviews"] = [review for review in record["reviews"] if review["draft"] != "1"]
        result = candidate.check()
        assert result.returncode == 1, result.stdout
        assert re.search(r"\b(?:tasks?|order|count|draft 1)\b", result.stderr.lower()), result.stderr
        assert result.stdout == "" and "Traceback" not in result.stderr

    @pytest.mark.parametrize("task,dependency,expected", [
        ("8", "7", ("6", ["5", "17"])),
        ("19", "7", ("17", ["5", "6"])),
        ("19", "8", ("17", ["5", "6"])),
    ])
    def test_withholds_only_the_child_waiting_for_an_additional_incomplete_task(
        self, *, candidate, task, dependency, expected,
    ):
        held, ready = expected
        for record in (candidate.expected, candidate.observed):
            dependent = next(row for row in record["tasks"] if row["id"] == task)
            dependent["needs"].append(dependency)
        with candidate.match() as report:
            assert report.get("held") == [held]
            assert report["ready"] == ready


class TestReleaseConditions:
    def test_accepts_five_approved_discovery_receipts_from_a_separate_host(self, candidate):
        replay_capture(candidate)
        discovery_checks.compare_approvals(plan=candidate.expected, probes=candidate.observed["discovery"])
        with candidate.match() as report:
            assert report.get("run") == RUN
            assert set(report["codex"]) == set(SKILLS)
            assert report["claude"]["counts"][CLAUDE] == 4

    @pytest.mark.parametrize("label", [CODEX, "claude-none", "claude-swarm", "claude-dispatch", CLAUDE])
    def test_binds_each_discovery_record_to_the_approved_run_stage_and_revision(self, *, candidate, label):
        probe = candidate.observed["discovery"][label]
        probe["exit"]["pid"] += 1000
        if label != CODEX:
            probe["stdout"][0]["response"]["response"]["pid"] = probe["exit"]["pid"]
        hold_discovery(candidate=candidate, label=label, field="sha256")

    @pytest.mark.parametrize("field", ["run", "stage", "commit", "sha256"])
    @pytest.mark.parametrize("change", ["missing", "stale"])
    def test_requires_every_discovery_identity_field(self, *, candidate, field, change):
        receipt = candidate.expected["discovery"]["claude-swarm"]
        if change == "missing":
            del receipt[field]
        else:
            receipt[field] = {"run": "worker-other", "stage": "rehearsal",
                              "commit": candidate.expected["master"], "sha256": "a" * 64}[field]
        hold_discovery(candidate=candidate, label="claude-swarm", field=field)

    def test_requires_independent_discovery_approvals(self, candidate):
        del candidate.expected["discovery"]
        candidate.hold("discovery")

    def test_rejects_a_missing_probe_approval(self, candidate):
        del candidate.expected["discovery"]["claude-dispatch"]
        hold_discovery(candidate=candidate, label="claude-dispatch", field="discovery")

    @pytest.mark.parametrize("defect,reason", [
        ("pending-cycle", "task"), ("unknown-task", "task"),
        ("missing-2", "draft"), ("missing-3", "draft"), ("missing-2-3", "draft"),
        ("5-Pending", "gate"), ("6-Pending", "gate"), ("17-Pending", "gate"),
        ("5-Done", "gate"), ("6-Done", "gate"), ("17-Done", "gate"),
    ])
    def test_holds_incomplete_delivery_graphs_and_pending_cycles_before_reporting_ready_children(
        self, *, candidate, defect, reason,
    ):
        for plan in (candidate.expected, candidate.observed):
            invalid_delivery(plan=plan, defect=defect)
        with pytest.raises(ValueError, match=reason):
            delivery_checks.compare_delivery(candidate.expected)

    @pytest.mark.parametrize("label,source", [
        (CODEX, "executable"), (CLAUDE, "executable"), (CODEX, "sandbox"), (CLAUDE, "sandbox"),
        (CLAUDE, "managed"), ("claude-none", "managed"),
    ])
    def test_checks_approved_executable_wrapper_and_managed_discovery_sources_against_independent_expectations(
        self, *, candidate, label, source,
    ):
        receipt = candidate.expected["discovery"][label]
        if source == "managed":
            receipt["managed"] = str(candidate.root / "approved" / "skills")
        elif source == "executable":
            binary = str(candidate.root / label.split("-")[0] / "approved")
            receipt["command"][4] = "BIN=" + binary
            receipt["command"][7] = binary
        else:
            receipt["command"][1] = "--unexpected"
        hold_discovery(candidate=candidate, label=label, field="managed" if source == "managed" else "command")

    @pytest.mark.parametrize("change", ["replay", "repeat-with-reads", "plan-section.py", "parse-fences.py"])
    def test_preserves_required_repeated_helper_loads_and_rejects_extra_compile_and_execution_events(
        self, *, candidate, change,
    ):
        replay_capture(candidate)
        change_helper_loads(audit=candidate.observed["worker"]["audit"], change=change)
        with pytest.raises(ValueError, match="worker"):
            check_worker_capture(candidate)

    def test_help_explains_the_three_exit_codes(self, candidate):
        result = candidate.invoke("--help")
        help_text = result.stdout.lower()
        assert {"0", "1", "2"} <= set(re.findall(r"\b[012]\b", help_text)), result.stdout
        assert "usage" in help_text
        assert "EXPECTED" in result.stdout and "OBSERVED" in result.stdout
        assert result.returncode == 0 and result.stderr == ""

    @pytest.mark.parametrize("args", [(), ("expected.json",), ("--unknown",), ("a", "b", "c")])
    def test_distinguishes_usage_errors_from_identified_verification_holds(self, *, candidate, args):
        result = candidate.invoke(*args)
        assert result.returncode == 2, result.stderr
        assert result.stdout == "" and "usage" in result.stderr.lower()
        assert "Traceback" not in result.stderr

    @pytest.mark.parametrize("stage,reason", [("final", "worker"), ("rehearsal", "worker"), ("final", "json")])
    def test_identifies_the_failed_check_stage_and_revision_on_hold(self, *, candidate, stage, reason):
        if stage == "rehearsal":
            for record in (candidate.expected, candidate.observed):
                record["stage"] = stage
                record["authority"]["scope"] = "rehearse"
            for receipt in candidate.expected["discovery"].values():
                receipt["stage"] = stage
        if reason == "worker":
            del candidate.observed["worker"]
            contract = candidate.expected.pop("worker")
            receipts = candidate.expected.pop("discovery")
            incomplete = candidate.check()
            assert "worker" in incomplete.stderr.lower(), incomplete.stderr
            assert stage in incomplete.stderr and candidate.expected["commit"] in incomplete.stderr, incomplete.stderr
            assert incomplete.returncode == 1 and incomplete.stdout == ""
            assert "Traceback" not in incomplete.stderr
            candidate.expected.update(worker=contract, discovery=receipts)
            result = candidate.check()
        else:
            result = candidate.check(raw='{"worker":')
        assert stage in result.stderr and candidate.expected["commit"] in result.stderr, result.stderr
        assert reason in result.stderr.lower()
        assert result.returncode == 1 and result.stdout == ""
        assert "Traceback" not in result.stderr


@pytest.fixture
def linux_worker(candidate):
    worker = candidate.observed["worker"]
    for event in worker["audit"]:
        if event["event"] == "open" and event["mode"] == "r":
            event["flags"] = 524288
    delivery_dir = Path(worker["cwd"]) / ".git" / f"delivery-{RUN}"
    worker["audit"].append({"event": "os.mkdir", "path": str(delivery_dir)})

    def with_lock(lock_flags):
        worker["audit"].append({
            "event": "open", "path": str(delivery_dir / "coordinator.lock"), "mode": None, "flags": lock_flags,
        })
        return candidate

    return with_lock


def assert_clean_linux_worker(candidate):
    result = candidate.check()
    with candidate.match(result) as report:
        assert report.get("worker", {}).get("helper") == candidate.expected["worker"]["helper"], result.stderr
        assert report["worker"]["run"] == RUN
        assert report["worker"]["commit"] == candidate.expected["commit"]


class TestPortableWorkerLock:
    def test_accepts_a_clean_worker_using_the_linux_arm64_coordinator_lock(self, linux_worker):
        assert_clean_linux_worker(linux_worker(lock_flags=557121))

    def test_accepts_a_clean_worker_using_the_linux_generic_coordinator_lock(self, linux_worker):
        assert_clean_linux_worker(linux_worker(lock_flags=655425))

    def test_rejects_truncation_without_no_follow(self, linux_worker):
        result = linux_worker(lock_flags=524865).check()
        assert result.returncode == 1, result.stdout
        assert "lock" in result.stderr.lower()
        assert "Traceback" not in result.stderr
        assert result.stdout == ""


def assert_worker_flag_hold(candidate):
    result = candidate.check()
    assert result.returncode == 1, result.stdout
    diagnostic = result.stderr.lower()
    assert "worker" in diagnostic
    assert any(term in diagnostic for term in ("read", "lock", "flag", "platform")), result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""


class TestWorkerFlagFamily:
    @pytest.mark.parametrize("initial_flags,last_flags", [
        pytest.param(16777216, 524288, id="darwin-then-linux"),
        pytest.param(524288, 16777216, id="linux-then-darwin"),
    ])
    def test_rejects_mixed_worker_reads_even_when_only_the_last_read_differs(
        self, *, candidate, initial_flags, last_flags,
    ):
        audit = candidate.observed["worker"]["audit"]
        reads = [event for event in audit if event["event"] == "open" and event["mode"] == "r"]
        for read in reads[:-1]:
            read["flags"] = initial_flags
        reads[-1]["flags"] = last_flags
        assert_worker_flag_hold(candidate)

    @pytest.mark.parametrize("lock_flags", [pytest.param(557121, id="arm64"), pytest.param(655425, id="generic")])
    def test_rejects_linux_coordinator_lock_flags_with_darwin_reads(self, *, candidate, lock_flags):
        replay_capture(candidate)
        candidate.observed["worker"]["audit"][-1]["flags"] = lock_flags
        assert_worker_flag_hold(candidate)

    def test_rejects_darwin_coordinator_lock_flags_with_linux_reads(self, linux_worker):
        assert_worker_flag_hold(linux_worker(lock_flags=16777985))
