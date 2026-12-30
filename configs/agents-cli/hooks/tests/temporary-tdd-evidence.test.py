import hashlib
import json
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tdd_commit_evidence_test_support import (
    AGENT_ID,
    CAPTURE_SCRIPT,
    CAPTURE_SCRIPT_CALL,
    EVIDENCE,
    GIT_ENV,
    OTHER_LABEL,
    RAW_LOG_DIR,
    RED_PIN_DIR,
    RED_PIN_STORE,
    RED_VERIFIER,
    RUN_LABEL,
    bash_run_records,
    check_codex_commit,
    checklist_write_record,
    codex_checklist_patch_records,
    codex_exec_records,
    codex_session_meta_record,
    commit_all,
    committed_capture_install,
    copy_repo_template,
    deny_reason,
    git,
    git_repo,
    payload,
    prompt_record,
    remove_evidence_files as remove_evidence_files,
    run_hook_in_process,
    write_agent_transcript,
)


GREEN_CODER = "tdd-green-coder"
CODER_ID = "a2c9e1d4e3f5a6b78"
REASON = "Permanent coverage would require a simulator for a retired register"
EXPECT = "register lost cents on refund"
APPROVE = f"{CAPTURE_SCRIPT_CALL} --approve-temporary --label {RUN_LABEL}"
COMMIT_FIX = "git commit -m 'fix: preserve refund cents' -- amount.py"
RED_LOG = RAW_LOG_DIR / "red.txt"
GREEN_LOG = RAW_LOG_DIR / "green.txt"
SCRIPT = RAW_LOG_DIR / "refund.py"
EXPORT = RAW_LOG_DIR / "refund.txt"
INLINE = 'python3 -c "import amount; assert amount.refund == 107, amount.failure"'
BROKEN = f"failure = {EXPECT!r}\nrefund = 0\n"
FIXED = BROKEN.replace("refund = 0", "refund = 107")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setitem(GIT_ENV, "HOME", str(home))
    copy_repo_template(
        home / ".claude", tmp_path.parent / "temporary-install",
        lambda root: committed_capture_install(root, script_contents=CAPTURE_SCRIPT.read_bytes()),
    )
    RAW_LOG_DIR.mkdir()
    workspace = git_repo(tmp_path)
    (workspace / "amount.py").write_text(BROKEN)
    commit_all(workspace, "import old register export")
    return workspace


@dataclass(frozen=True)
class Check:
    command: str = INLINE
    inputs: tuple[Path, ...] = ()
    reason: str = REASON
    expect: str = EXPECT

    def options(self):
        paths = [arg for path in self.inputs for arg in ("--input", str(path))]
        return ["--temporary", "--reason", self.reason, "--expect", self.expect, *paths]


def file_check():
    SCRIPT.write_text(
        "import runpy, sys\n"
        "from pathlib import Path\n"
        "amount = runpy.run_path('amount.py')\n"
        "assert amount['refund'] == int(Path(sys.argv[1]).read_text()), amount['failure']\n"
    )
    EXPORT.write_text("107\n")
    return Check(f"python3 {SCRIPT} {EXPORT}", (SCRIPT, EXPORT))


@dataclass(frozen=True)
class Run:
    kind: str
    log_path: Path | None


RED = Run("RED", RED_LOG)
GREEN = Run("GREEN", GREEN_LOG)


@dataclass(frozen=True)
class Capture:
    command: str
    output: str
    status: int
    launched: str
    run: Run

    def records(self, vendor):
        if vendor == "codex":
            script = f"text(await tools.exec_command({{cmd:{json.dumps(self.command)}}}));\n"
            records = codex_exec_records(f"call_{self.run.kind}", script, self.output)
        else:
            records = bash_run_records(f"toolu_{self.run.kind}", self.command, self.output, is_error=self.status != 0)
        return [dict(record, timestamp=self.launched) for record in records]


def capture(repo, run, check=Check(), *, options=None, use_cd=False):
    arguments = ["--label", RUN_LABEL, "--kind", run.kind]
    arguments.extend(check.options() if options is None else options)
    if run.log_path is not None:
        arguments.extend(["--log", str(run.log_path)])
    arguments.extend(["--", check.command])
    command = f"{CAPTURE_SCRIPT_CALL} {shlex.join(arguments)}"
    launched = datetime.now(timezone.utc).isoformat()
    result = subprocess.run(
        [sys.executable, str(CAPTURE_SCRIPT), *arguments], env=GIT_ENV, cwd=repo, capture_output=True, text=True
    )
    launch = f"cd {repo} && {command}" if use_cd else command
    return Capture(launch, result.stdout + result.stderr, result.returncode, launched, run)


@dataclass(frozen=True)
class Agent:
    role: str
    agent_id: str


VERIFIER = Agent(RED_VERIFIER, AGENT_ID)


def gate(repo, records, *, command, agent, vendor):
    if vendor == "codex":
        meta = codex_session_meta_record()
        thread_id = {
            AGENT_ID: meta["payload"]["id"],
            CODER_ID: "01a21823-3890-7671-8d28-0a894db6bab7",
        }.get(agent.agent_id, agent.agent_id)
        meta["payload"]["id"] = thread_id
        meta["payload"]["source"]["subagent"]["thread_spawn"]["agent_role"] = agent.role
        return check_codex_commit(
            repo.parent, [meta, *records], command, agent_type=agent.role, agent_id=thread_id, cwd=str(repo)
        )
    transcript = write_agent_transcript(repo.parent, records)
    source = transcript.with_suffix("") / "subagents" / f"agent-{AGENT_ID}.jsonl"
    source.rename(source.with_name(f"agent-{agent.agent_id}.jsonl"))
    fields = payload(command, transcript, agent_type=agent.role, agent_id=agent.agent_id, cwd=str(repo))
    return deny_reason(run_hook_in_process(json.dumps(fields)))


def approve(repo, red, *, vendor="claude", agent=VERIFIER, command=APPROVE):
    records = red.records(vendor)
    log_path = red.run.log_path
    if log_path is not None and log_path.exists():
        read_log = f"cat {log_path}"
        if vendor == "codex":
            script = f"text(await tools.exec_command({{cmd:{json.dumps(read_log)}}}));\n"
            records += codex_exec_records("call_read", script, log_path.read_text())
        else:
            records += bash_run_records("toolu_read", read_log, log_path.read_text())
    return gate(repo, records, command=command, agent=agent, vendor=vendor)


def commit_problem(repo, green, *, vendor="claude", agent_id=CODER_ID, command=COMMIT_FIX):
    checklist = codex_checklist_patch_records() if vendor == "codex" else [checklist_write_record()]
    records = [*checklist, *green.records(vendor)]
    return gate(repo, records, command=command, agent=Agent(GREEN_CODER, agent_id), vendor=vendor)


def verified_failure(repo, check=Check(), *, vendor="claude", use_cd=False):
    red = capture(repo, RED, check, use_cd=use_cd)
    assert red.status == 1, red.output
    assert approve(repo, red, vendor=vendor) is None
    return red


def passing_replay(repo, check=Check(), *, log_path=GREEN_LOG, options=None, use_cd=False):
    (repo / "amount.py").write_text(FIXED)
    green = capture(repo, Run("GREEN", log_path), check, options=options, use_cd=use_cd)
    assert green.status == 0, green.output
    return green


@pytest.mark.parametrize("vendor", ["claude", "codex"])
def test_an_approved_inline_failure_and_silent_success_allow_the_fix_without_a_test_commit(repo, vendor):
    red = verified_failure(repo, vendor=vendor)
    assert EXPECT in red.output
    green = passing_replay(repo)
    assert GREEN_LOG.read_bytes() == b""
    assert commit_problem(repo, green, vendor=vendor) is None


@pytest.mark.parametrize("vendor", ["claude", "codex"])
def test_only_the_latest_passing_replay_with_its_own_stamp_can_authorize_the_fix(repo, vendor):
    verified_failure(repo, vendor=vendor)
    first = passing_replay(repo)
    assert commit_problem(repo, first, vendor=vendor) is None

    (repo / "amount.py").write_text(BROKEN)
    failed = capture(repo, Run("GREEN", RAW_LOG_DIR / "failed-replay.txt"))
    assert failed.status == 1, failed.output
    after_failure = commit_problem(repo, first, vendor=vendor)

    last = passing_replay(repo, log_path=RAW_LOG_DIR / "repaired-replay.txt")
    stale_stamp = commit_problem(repo, first, vendor=vendor)
    repaired = commit_problem(repo, last, vendor=vendor)
    assert (after_failure is None, stale_stamp is None, repaired is None) == (False, False, True)


@pytest.mark.parametrize("vendor", ["claude", "codex"])
def test_a_fresh_verifier_cannot_reopen_a_temporary_label_after_a_passing_replay(repo, vendor):
    verified_failure(repo, vendor=vendor)
    green = passing_replay(repo)
    assert commit_problem(repo, green, vendor=vendor) is None

    (repo / "amount.py").write_text(BROKEN)
    second_log = RAW_LOG_DIR / "second-failure.txt"
    second = capture(repo, Run("RED", second_log))
    assert second.status == 1, second.output
    verifier = "01a21823-3890-7671-8d28-0a894db6bab8" if vendor == "codex" else "a3c9e1d4e3f5a6b79"
    assert approve(repo, second, vendor=vendor, agent=Agent(RED_VERIFIER, verifier)) is not None


def test_an_approved_script_and_export_can_be_replayed_from_the_explicit_worktree(repo):
    check = file_check()
    verified_failure(repo, check, use_cd=True)
    green = passing_replay(repo, check, use_cd=True)
    command = f"git -C {repo} commit -m 'fix: preserve refund cents' -- amount.py"
    assert commit_problem(repo, green, command=command) is None


def test_the_verifier_can_approve_a_pytest_failure_with_the_expected_assertion(repo):
    SCRIPT.write_text(
        "import runpy\n"
        "def test_refund():\n"
        "    amount = runpy.run_path('amount.py')\n"
        "    assert amount['refund'] == 107, amount['failure']\n"
    )
    check = Check(f"pytest -q {SCRIPT}", (SCRIPT,))
    verified_failure(repo, check)
    assert commit_problem(repo, passing_replay(repo, check)) is None


@pytest.mark.parametrize(
    "options",
    [
        pytest.param(["--temporary", "--expect", EXPECT], id="missing-reason"),
        pytest.param(Check(reason="   ").options(), id="blank-reason"),
        pytest.param(["--temporary", "--reason", REASON], id="missing-expectation"),
        pytest.param(Check(expect="   ").options(), id="blank-expectation"),
        pytest.param(Check(inputs=(Path("amount.py"),)).options(), id="relative-input"),
        pytest.param(Check(inputs=(RAW_LOG_DIR / "absent",)).options(), id="missing-input"),
        pytest.param(Check(inputs=(RAW_LOG_DIR,)).options(), id="directory-input"),
    ],
)
def test_the_capture_refuses_incomplete_or_unsafe_options_before_running_the_check(repo, options):
    invalid = capture(repo, RED, Check("touch ran"), options=options)
    assert invalid.status == 2
    assert not (repo / "ran").exists()
    assert not EVIDENCE.exists()
    assert capture(repo, RED).status == 1


@pytest.mark.parametrize("kind", ["RED", "GREEN", "NEVER-RED"])
def test_both_temporary_runs_need_a_log_and_a_never_red_run_is_ineligible_even_with_one(repo, kind):
    result = capture(repo, Run(kind, GREEN_LOG if kind == "NEVER-RED" else None))
    assert result.status == 2
    assert not EVIDENCE.exists()
    assert capture(repo, RED).status == 1


def test_the_capture_refuses_a_symlinked_input_before_it_runs(repo):
    SCRIPT.symlink_to(repo / "amount.py")
    result = capture(repo, RED, Check("touch ran", (SCRIPT,)))
    assert result.status == 2
    assert not (repo / "ran").exists()
    assert capture(repo, RED).status == 1


def test_a_temporary_script_named_in_the_command_must_be_declared(repo):
    check = file_check()
    red = capture(repo, RED, replace(check, inputs=(EXPORT,)))
    assert red.status == 2
    assert not EVIDENCE.exists()
    assert capture(repo, RED, check).status == 1


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("true", id="success"),
        pytest.param('python3 -c "import amount; print(amount.failure); import missing_register_module"', id="import"),
        pytest.param('python3 -c "import amount; print(amount.failure); assert False, 999"', id="other-assertion"),
        pytest.param('python3 -c "import amount; print(amount.failure); exit(1)"', id="no-assertion"),
    ],
)
def test_approval_requires_the_expected_assertion_to_fail(repo, command):
    red = capture(repo, RED, Check(command))
    assert "evidence-stamp: RED" in red.output
    assert approve(repo, red) is not None


@pytest.mark.parametrize(
    "request_change",
    [
        pytest.param({"agent": Agent(GREEN_CODER, AGENT_ID)}, id="coder"),
        pytest.param({"command": f"{CAPTURE_SCRIPT_CALL} --approve-temporary --label {OTHER_LABEL}"}, id="other-label"),
        pytest.param({"command": APPROVE + " && true"}, id="chained"),
    ],
)
def test_approval_requires_a_standalone_call_by_the_verifier_for_its_label(repo, request_change):
    red = capture(repo, RED)
    assert red.status == 1, red.output
    assert approve(repo, red, **request_change) is not None


@pytest.mark.parametrize("missing", ["launch", "stamp", "transcript"])
def test_the_verifier_needs_its_own_matching_capture_transcript(repo, missing):
    red = capture(repo, RED)
    assert red.status == 1, red.output
    records = red.records("claude")
    incomplete = {"launch": records[1:], "stamp": records[:1], "transcript": [prompt_record(red.output)]}
    reason = gate(repo, incomplete[missing], command=APPROVE, agent=VERIFIER, vendor="claude")
    assert reason is not None


@pytest.mark.parametrize("damage", ["remove", "rewrite"])
def test_approval_requires_the_original_failure_log(repo, damage):
    red = capture(repo, RED)
    assert red.status == 1, red.output
    if damage == "remove":
        RED_LOG.unlink()
    else:
        RED_LOG.write_text(f"AssertionError: {EXPECT}\n")
    assert approve(repo, red) is not None


def test_a_passing_rerun_cannot_authorize_a_fix_without_verifier_approval(repo):
    red = capture(repo, RED)
    assert red.status == 1, red.output
    green = passing_replay(repo)
    assert commit_problem(repo, green) is not None


def test_an_ordinary_failure_pin_alone_cannot_authorize_a_temporary_check(repo):
    red = capture(repo, RED)
    assert red.status == 1, red.output
    digest = hashlib.sha256(RED_LOG.read_bytes()).hexdigest()
    RED_PIN_DIR.mkdir(mode=0o700, exist_ok=True)
    RED_PIN_STORE.write_text(f"{digest}\t{RED_LOG}\n")
    RED_PIN_STORE.chmod(0o600)
    green = passing_replay(repo)
    assert commit_problem(repo, green) is not None


def test_the_fix_loses_approval_if_the_trusted_proof_disappears(repo):
    verified_failure(repo)
    green = passing_replay(repo)
    assert RED_PIN_DIR.is_dir()
    for proof in RED_PIN_DIR.iterdir():
        if proof.is_file():
            proof.chmod(0o600)
            proof.unlink()
    assert commit_problem(repo, green) is not None


def test_a_failing_rerun_blocks_the_fix(repo):
    verified_failure(repo)
    green = capture(repo, GREEN)
    assert green.status == 1, green.output
    assert commit_problem(repo, green) is not None


def test_the_verifier_cannot_replay_its_own_approval_as_the_coder(repo):
    verified_failure(repo)
    green = passing_replay(repo)
    assert commit_problem(repo, green, agent_id=AGENT_ID) is not None


def test_a_passing_run_launched_before_approval_cannot_authorize_a_fix(repo):
    early = datetime.now(timezone.utc).isoformat()
    verified_failure(repo)
    green = passing_replay(repo)
    assert commit_problem(repo, replace(green, launched=early)) is not None


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"command": "true"}, id="different-command"),
        pytest.param({"expect": "another failure"}, id="different-expectation"),
        pytest.param({"reason": "different reason"}, id="different-reason"),
    ],
)
def test_the_rerun_must_repeat_the_approved_check_and_its_reason(repo, change):
    verified_failure(repo)
    (repo / "amount.py").write_text(FIXED)
    green = capture(repo, GREEN, Check(**change))
    assert commit_problem(repo, green) is not None


@pytest.mark.parametrize("path", [SCRIPT, EXPORT], ids=["script", "export"])
def test_even_a_passing_rerun_cannot_use_edited_inputs(repo, path):
    check = file_check()
    verified_failure(repo, check)
    path.write_text(path.read_text() + "\n")
    (repo / "amount.py").write_text(FIXED)
    green = capture(repo, GREEN, check)
    assert commit_problem(repo, green) is not None


def test_the_coder_cannot_drop_an_input_declaration(repo):
    check = file_check()
    verified_failure(repo, check)
    (repo / "amount.py").write_text(FIXED)
    green = capture(repo, GREEN, replace(check, inputs=(SCRIPT,)))
    assert commit_problem(repo, green) is not None


def test_a_script_cannot_rewrite_a_declared_input_during_capture(repo):
    check = file_check()
    EXPORT.write_text("108\n")
    SCRIPT.write_text(SCRIPT.read_text().replace("amount = ", "Path(sys.argv[1]).write_text('107')\namount = "))
    red = capture(repo, RED, check)
    assert "evidence-stamp: RED" not in red.output
    assert capture(repo, RED).status == 1


def test_the_fix_is_blocked_if_the_export_changes_after_the_passing_run(repo):
    check = file_check()
    verified_failure(repo, check)
    green = passing_replay(repo, check)
    EXPORT.write_text("108\n")
    assert commit_problem(repo, green) is not None


def test_an_ordinary_green_cannot_close_a_temporary_failure(repo):
    verified_failure(repo)
    green = passing_replay(repo, options=[])
    assert commit_problem(repo, green) is not None


def test_erasing_the_temporary_marker_cannot_turn_a_failure_into_ordinary_evidence(repo):
    verified_failure(repo)
    evidence = EVIDENCE.read_text()
    assert "temporary" in evidence.lower()
    EVIDENCE.write_text(re.sub("temporary", "", evidence, flags=re.IGNORECASE))
    green = passing_replay(repo, options=[])
    assert commit_problem(repo, green) is not None


@pytest.mark.parametrize("log", [RED_LOG, GREEN_LOG], ids=["red", "green"])
def test_rewriting_a_log_after_the_rerun_blocks_the_fix(repo, log):
    verified_failure(repo)
    green = passing_replay(repo)
    log.write_text("edited log\n")
    assert commit_problem(repo, green) is not None


def test_an_edited_justification_loses_the_verifier_approval(repo):
    verified_failure(repo)
    green = passing_replay(repo)
    evidence = EVIDENCE.read_text()
    assert REASON in evidence
    EVIDENCE.write_text(evidence.replace(REASON, "another reason", 1))
    assert commit_problem(repo, green) is not None


def test_the_same_failure_output_cannot_authorize_a_different_command(repo):
    verified_failure(repo)
    changed = Check(command=INLINE + " ")
    second = capture(repo, RED, changed)
    assert second.status == 1, second.output
    green = passing_replay(repo, changed)
    assert commit_problem(repo, green) is not None


@pytest.mark.parametrize("location", ["head", "worktree"])
def test_approval_belongs_to_the_original_head_and_worktree(repo, location):
    verified_failure(repo)
    if location == "worktree":
        target = repo.parent / "another"
        git(repo, "worktree", "add", "-q", "--detach", str(target), "HEAD")
    else:
        target = repo
        (repo / "release.txt").write_text("new release\n")
        commit_all(repo, "advance the release")
    green = passing_replay(target)
    assert commit_problem(target, green) is not None
