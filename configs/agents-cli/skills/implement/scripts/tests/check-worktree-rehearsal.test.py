import json
import shutil
import subprocess
import sys
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import implement_cli_support as support

SCRIPT = support.SCRIPTS_DIR / "check-worktree-rehearsal.py"
SKILLS = ("implement", "git-worktrees", "swarm", "dispatch-and-verify-agent")
HELPERS = (
    "skills/implement/scripts/schedule-ready-work.py",
    "skills/implement/scripts/check-pr-dependencies-ready.py",
)
ROOT = "configs/agents-cli"
CODEX = "codex-all"
CLAUDE = "claude-all"
CHILDREN = ("5", "6", "17")
RUN = "worker-lakeview"
BASES = {"1": "master", "2": "master", "3": "draft-2", "4": "draft-3",
         "5": "draft-4", "6": "draft-4", "17": "draft-4"}


def git(*args, repo):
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
            for relative in HELPERS:
                helper = repo / ROOT / relative
                helper.parent.mkdir(exist_ok=True)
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
        audit.extend([
            {"event": "open", "path": path, "mode": "r", "flags": 16777216},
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
        pid = 78345 + len(probes)
        probe = {"input": request, "exit": {"pid": pid, "exit": 0}, "stdout": response, "stderr": ""}
        if client == "claude":
            response[0]["response"]["response"]["pid"] = pid
            count = len(names)
            probe["debug"] = (
                f"[DEBUG] Loading skills from: managed=/Library/Application Support/ClaudeCode/.claude/skills, "
                f"user={root}/skills, project=[]\n"
                f"[DEBUG] Loaded {count} unique skills ({count} unconditional, 0 conditional, managed: 0, "
                f"user: {count}, project: 0, additional: 0, legacy commands: 0)\n"
                f"[DEBUG] getSkills returning: {count} skill dir commands, 0 plugin skills, "
                "33 bundled skills, 1 builtin plugin skills\n"
            )
        probes[label] = probe
    return probes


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
        before = snapshot(self.root)
        result = subprocess.run(
            [sys.executable, SCRIPT, expected, observed], capture_output=True, text=True,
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
    discovery = json.dumps(observed["discovery"]).replace(str(candidate.repo), host)
    observed["discovery"] = json.loads(discovery)
    observed["discovery"][CODEX]["stdout"].insert(1, {
        "method": "remoteControl/status/changed", "emittedAtMs": 1798482086262,
        "params": {"status": "disabled", "serverName": "fixture", "installationId": "local", "environmentId": None},
    })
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
    pinned = candidate.repo / ROOT / HELPERS[1]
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
        worker["audit"][5]["sha256"] = "0" * 64
    elif defect == "exec":
        worker["audit"].pop(6)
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
    repo = candidate.repo
    parent = candidate.expected["drafts"][1]
    git("update-ref", "-d", "refs/heads/draft-2", repo=repo)
    git("update-ref", "-d", "refs/remotes/origin/draft-2", repo=repo)
    if condition == "deleted":
        return candidate.hold("tip")
    tree = git("rev-parse", "draft-1^{tree}" if condition == "unrelated-tree" else parent["tip"] + "^{tree}", repo=repo)
    landed = git("commit-tree", tree, "-p", "master", "-m", "Squash rename", repo=repo)
    git("update-ref", "refs/remotes/origin/master", landed, repo=repo)
    for record in (candidate.expected, candidate.observed):
        record["master"] = landed
        record["drafts"][1]["status"] = "squashed"
        record["drafts"][2].update(base="master", base_tip=landed)
        if condition != "squashed":
            record["integrations"] = [{"draft": "2", "tip": parent["tip"], "landed": landed, "tree": tree}]
    if condition == "landed":
        with candidate.match() as report:
            assert report.get("bases", {}).get("3") == "master"
    else:
        candidate.hold("integration")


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
