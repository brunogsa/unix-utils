import json
import os
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

import implement_cli_support as support
import rehearsal_capture
import rehearsal_worker as contract


@pytest.fixture
def audit(*, tmp_path, monkeypatch):
    hooks = []
    root = tmp_path / "candidate"
    with monkeypatch.context() as patch:
        patch.setattr(sys, "addaudithook", hooks.append)
        events = rehearsal_capture.observe(root)
    record, = hooks
    return root, record, events


def test_audit_ignores_unrelated_reads_but_records_changes_outside_the_checkout(audit):
    root, record, events = audit
    skill = str(root / "SKILL.md")
    external = str(root.with_name("candidate-backup") / "SKILL.md")

    record("open", (external, "r", os.O_RDONLY))
    record("open", (skill, "r", os.O_RDONLY))
    record("open", (external, "r+", os.O_RDWR))
    record("os.remove", (external, -1))

    assert events == [
        {"event": "open", "path": skill, "mode": "r", "flags": os.O_RDONLY},
        {"event": "open", "path": external, "mode": "r+", "flags": os.O_RDWR},
        {"event": "os.remove", "path": external},
    ]


def test_audit_records_the_compiled_bytes_and_execution_only_for_candidate_code(audit):
    root, record, events = audit
    helper = str(root / "schedule.py")
    external = str(root.parent / "settings.py")
    source = "label = 'conciliação'"
    for path in (external, helper):
        record("compile", (source, path))
        record("exec", (compile(source, path, "exec"),))

    assert events == [
        {"event": "compile", "path": helper, "bytes": len(source.encode()), "sha256": sha256(source.encode()).hexdigest()},
        {"event": "exec", "path": helper},
    ]


def test_audit_records_the_git_directory_query_and_rejects_other_git_commands(audit):
    root, record, events = audit
    git = shutil.which("git")
    assert git is not None
    record("subprocess.Popen", ("git", contract.GIT_QUERY, root, None))
    with pytest.raises(ValueError, match="Git directory"):
        record("subprocess.Popen", ("git", ["git", "status"], root, None))

    assert events == [{
        "event": "subprocess.Popen", "argv": contract.GIT_QUERY, "cwd": str(root), "resolved": str(Path(git).resolve()),
    }]


def test_status_capture_audits_skill_reads_and_reports_the_saved_queue(tmp_path):
    scripts = support.SCRIPTS_DIR
    checkout = scripts.parents[4]
    root = checkout / contract.ROOT
    env = support.isolated_env(tmp_path)
    repo = tmp_path / "fixture"
    repo.mkdir()
    subprocess.run(["git", "init", "--template=", "-q"], cwd=repo, env=env, check=True, timeout=10)
    run = "invoices"
    queue = repo / ".git" / f"delivery-{run}"
    queue.mkdir()
    record = {"pending": [3], "completed": [1, 2]}
    (queue / "billing.json").write_text(json.dumps(record))
    request = {"run": run, "event": {"action": "status"}}

    result = subprocess.run(
        [sys.executable, "-B", "-X", f"pycache_prefix={tmp_path / 'cache'}",
         scripts / "rehearsal_capture.py", checkout, "a" * 40, run],
        cwd=repo, env=env, input=json.dumps(request), text=True, capture_output=True, timeout=15,
    )

    assert result.returncode == 0, result.stderr
    worker = json.loads(result.stdout)
    events = worker["audit"]
    reads = [event["path"] for event in events if event["event"] == "open" and event["mode"] == "r"]
    skills = [root / "skills" / name / "SKILL.md" for name in contract.SKILLS]
    assert reads[:len(skills)] == list(map(str, skills))
    helpers = {"checkout_inventory.py", "reserved_checkout.py"}
    checkout_reads = {Path(path) for path in reads if Path(path).name in helpers}
    assert checkout_reads == {root / "lib" / "checkout" / name for name in helpers}
    for name, path in zip(contract.SKILLS, skills, strict=True):
        assert worker["skills"][name]["sha256"] == sha256(path.read_bytes()).hexdigest()
    coordinator = str(root / contract.COORDINATOR)
    actions = [event["event"] for event in events if event.get("path") == coordinator]
    assert set(actions[:-2]) == {"open"}
    assert actions[-2:] == ["compile", "exec"]
    queries = [event["argv"] for event in events if event["event"] == "subprocess.Popen"]
    assert queries == [contract.GIT_QUERY]
    assert worker["helper"]["exit"] == 0
    assert json.loads(worker["helper"]["stdout"]) == {
        "status": "ok", "started": [], "held": [], "prs": {"billing": record},
    }
