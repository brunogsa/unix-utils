import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_reinjection_test_support import additional_context, pretend_notes_owned_by_another_user

HOOKS_DIR = Path(__file__).resolve().parents[1]
CHECKOUT_HOOKS_DIR = HOOKS_DIR.parent if HOOKS_DIR.name == "mutants" else HOOKS_DIR
HOOK = HOOKS_DIR / "post-codex-session-state-reinject.py"
SUBPROCESS_HOOK = CHECKOUT_HOOKS_DIR / HOOK.name
SCRIPTS_DIR = CHECKOUT_HOOKS_DIR.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
RUN_TASKLIST = SCRIPTS_DIR / "run-tasklist.py"
CODEX_SCRATCH_ROOT = Path("/tmp/agent-cli/codex")
NOTES_CAP_BYTES = 6000

EDIT_LINE = (
    "Edit it only through: python3 ~/unix-utils/configs/agents-cli/scripts/run-tasklist.py"
    " <add|start|done|cancel|drop|block|edit|progress|list|validate>"
)
SKILL_LINE = "Load the tasklist skill if you need the tasklist rules."
NOTES = "## Findings\n\n- The parser rejects CRLF headings (scripts/codex_tasklist.py:43).\n"


@pytest.fixture
def session_id():
    return str(uuid.uuid4())


@pytest.fixture
def scratchpad(session_id):
    session = CODEX_SCRATCH_ROOT / session_id
    path = session / "scratchpad"
    path.mkdir(parents=True)
    yield path
    shutil.rmtree(session, ignore_errors=True)


def codex_env(thread_id=None):
    env = {name: value for name, value in os.environ.items() if name != "CODEX_THREAD_ID"}
    if thread_id is not None:
        env["CODEX_THREAD_ID"] = thread_id
    return env


def run_hook(payload, thread_id=None, *, launch=False):
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    if not launch:
        return run_python_cli(SUBPROCESS_HOOK, stdin=stdin, env=codex_env(thread_id))
    return subprocess.run(
        [sys.executable, str(SUBPROCESS_HOOK)],
        input=stdin,
        env=codex_env(thread_id),
        capture_output=True,
        text=True,
    )


def session_start(source, session_id):
    return {"session_id": session_id, "hook_event_name": "SessionStart", "source": source}


def run_tasklist(tasklist, *args):
    completed = run_python_cli(RUN_TASKLIST, "--file", str(tasklist), *args, env=codex_env())
    assert completed.returncode == 0, completed.stderr


@pytest.fixture(scope="session")
def deploy_chain_tasklist_template(tmp_path_factory):
    tasklist = tmp_path_factory.mktemp("deploy-chain") / "tasklist.md"
    run_tasklist(tasklist, "add", "--category", "Task", "--title", "Build the parser")
    run_tasklist(tasklist, "add", "--category", "Task", "--title", "Write the CLI", "--blocked-by", "1")
    run_tasklist(tasklist, "add", "--category", "Task", "--title", "Deploy", "--blocked-by", "1,2")
    run_tasklist(tasklist, "done", "1")
    run_tasklist(tasklist, "start", "2")
    return tasklist


@pytest.fixture
def deploy_chain_tasklist(scratchpad, deploy_chain_tasklist_template):
    tasklist = scratchpad / "tasklist.md"
    shutil.copy(deploy_chain_tasklist_template, tasklist)
    return tasklist


class TestReinjection:
    @pytest.mark.parametrize("source", ["compact", "resume"])
    def test_puts_the_open_tasks_the_tasklist_cli_and_the_notes_back_in_context(
        self, scratchpad, session_id, source, deploy_chain_tasklist
    ):
        notes = scratchpad / "notes.md"
        notes.write_text(NOTES, encoding="utf-8")

        context = additional_context(run_hook(session_start(source, session_id), launch=True))

        assert context == (
            "This session's tasklist and notes, re-read from its Codex scratchpad.\n"
            "\n"
            f"Tasklist: {deploy_chain_tasklist}\n"
            "Open tasks:\n"
            "#2 [in_progress] [Task] Write the CLI\n"
            f"{EDIT_LINE}\n"
            f"{SKILL_LINE}\n"
            "\n"
            f"Notes: {notes}\n"
            f"{NOTES}"
        )

    @pytest.mark.parametrize("source", ["compact", "resume"])
    def test_puts_progress_before_open_tasks(self, scratchpad, source, reinject_hook, capsys):
        tasklist = scratchpad / "tasklist.md"
        verified_prefix = "**Verified** [Parser tests](pytest.log) passed: "
        verified = verified_prefix + "é" * (2000 - len(verified_prefix))
        remaining_prefix = "**Remaining** Run the integration tests: "
        remaining = remaining_prefix + "r" * (2000 - len(remaining_prefix))
        tasklist.write_text(
            "<!-- tasklist last-id: 2 -->\n\n"
            "<!-- tasklist progress -->\n"
            "## Progress\n\n"
            "**Tasks** 1 completed · 1 in progress · 0 pending · 0 canceled\n\n"
            f"{verified}\n\n"
            f"{remaining}Z\n\n"
            "**Next** Test import retries\n"
            "<!-- /tasklist progress -->\n\n"
            "### ◼ 1. [#1][Task] Verify imports\n\n"
            "**Status**: in_progress\n\n"
            "### ◼ 2. [#2][Task] Set up the fixture\n\n"
            "**Status**: completed\n",
            encoding="utf-8",
        )

        payload = session_start(source, scratchpad.parent.name)
        exit_code = reinject_hook.main(io.StringIO(json.dumps(payload)), {})
        captured = capsys.readouterr()
        assert exit_code == 0, captured.err
        output = json.loads(captured.out)["hookSpecificOutput"]
        assert output["hookEventName"] == "SessionStart"
        context = output["additionalContext"]

        assert context == (
            "This session's tasklist and notes, re-read from its Codex scratchpad.\n\n"
            f"Tasklist: {tasklist}\n"
            "## Progress\n\n"
            "**Tasks** 1 completed · 1 in progress · 0 pending · 0 canceled\n\n"
            f"{verified}\n\n"
            f"{remaining}…\n\n"
            "**Next** Test import retries\n\n"
            "Open tasks:\n#1 [in_progress] [Task] Verify imports\n"
            f"{EDIT_LINE}\n"
            f"{SKILL_LINE}\n"
        )

    @pytest.mark.parametrize("source", ["compact", "resume"])
    def test_recovery_slice_keeps_current_decisions_and_the_notes_path(self, scratchpad, session_id, source):
        notes = scratchpad / "notes.md"
        current = "## Decisions\n\n- Pause deployment until Ana approves.\n"
        original = current + "\n## History through 30 December\n\n- Deploy immediately.\n"
        notes.write_text(original, encoding="utf-8")

        context = additional_context(run_hook(session_start(source, session_id)))

        assert f"Notes: {notes}\n{current}" in context
        assert "Deploy immediately" not in context
        assert notes.read_text(encoding="utf-8") == original

    def test_recovery_slice_keeps_progress_active_tasks_direct_blockers_and_first_ready_task_per_pr(
        self, scratchpad, session_id
    ):
        tasklist = scratchpad / "tasklist.md"
        backlog = "".join(
            f"### {i}. [#{i}][Task] PR-7 · Backlog item {i}\n\n**Status**: pending\n\n"
            for i in range(11, 211)
        )
        original = (
            "<!-- tasklist last-id: 210 -->\n\n"
            "<!-- tasklist progress -->\n## Progress\n\n"
            "**Tasks** 1 completed · 2 in progress · 207 pending · 0 canceled\n\n"
            "**Verified** Dependencies installed\n\n**Remaining** Check fixtures\n\n"
            "**Next** Check migration safety\n"
            "<!-- /tasklist progress -->\n\n"
            "### ◼ 1. [#1][Task][Important] PR-7 · M03 · T9 · Move intake\n\n"
            "**Status**: in_progress\n\n**Blocked by**: #3, #4\n\n"
            "### ◼ 2. [#2][Task] PR-8 · Verify checkout\n\n**Status**: in_progress\n\n"
            "### 🔒 3. [#3][Task] Rebuild fixture\n\n**Status**: pending\n\n**Blocked by**: #8\n\n"
            "### ✓ 4. [#4][Task] Install dependencies\n\n**Status**: completed\n\n"
            "### 🔒 5. [#5][Task] PR-7 · Publish\n\n**Status**: pending\n\n**Blocked by**: #1\n\n"
            "### 6. [#6][Task] PR-7 · Test parser\n\n**Status**: pending\n\n"
            "### 7. [#7][Task] PR-8 · Test hooks\n\n**Status**: pending\n\n"
            "### 8. [#8][Task] Prepare fixtures\n\n**Status**: pending\n\n"
            "### 9. [#9][Task] More fixtures\n\n**Status**: pending\n\n"
            "### 10. [#10][Task] PR-9 · Future work\n\n**Status**: pending\n\n"
            + backlog
        )
        tasklist.write_text(original, encoding="utf-8")

        context = additional_context(run_hook(session_start("compact", session_id)))

        assert f"Tasklist: {tasklist}" in context
        assert "**Next** Check migration safety" in context
        for title in ("Move intake", "Verify checkout", "Rebuild fixture", "Test parser", "Test hooks", "Prepare fixtures"):
            assert context.count(title) == 1
        for title in ("Install dependencies", "Publish", "More fixtures", "Future work", "Backlog item"):
            assert title not in context
        assert tasklist.read_text(encoding="utf-8") == original

    def test_leaves_out_completed_and_canceled_tasks(self, session_id, deploy_chain_tasklist):
        run_tasklist(deploy_chain_tasklist, "cancel", "3")

        context = additional_context(run_hook(session_start("compact", session_id)))

        assert "Build the parser" not in context
        assert "Deploy" not in context
        assert "#2 [in_progress] [Task] Write the CLI" in context

    def test_says_there_are_no_open_tasks_when_every_task_is_finished(self, scratchpad, session_id):
        tasklist = scratchpad / "tasklist.md"
        run_tasklist(tasklist, "add", "--category", "Task", "--title", "Build the parser")
        run_tasklist(tasklist, "done", "1")

        context = additional_context(run_hook(session_start("compact", session_id)))

        assert "Open tasks: none\n" in context

    def test_injects_only_the_tasklist_when_the_session_has_no_notes(self, session_id, deploy_chain_tasklist):
        context = additional_context(run_hook(session_start("compact", session_id)))

        assert f"Tasklist: {deploy_chain_tasklist}\n" in context
        assert context.endswith(f"{SKILL_LINE}\n")
        assert "Notes:" not in context

    def test_injects_only_the_notes_when_the_session_has_no_tasklist(self, scratchpad, session_id):
        notes = scratchpad / "notes.md"
        notes.write_text(NOTES, encoding="utf-8")

        context = additional_context(run_hook(session_start("compact", session_id)))

        assert context.endswith(f"Notes: {notes}\n{NOTES}")
        assert "Tasklist:" not in context
        assert "run-tasklist.py" not in context

    def test_resolves_the_session_from_the_codex_thread_id_when_the_payload_names_none(self, scratchpad, session_id):
        notes = scratchpad / "notes.md"
        notes.write_text(NOTES, encoding="utf-8")

        context = additional_context(run_hook({"source": "compact"}, thread_id=session_id))

        assert f"Notes: {notes}\n" in context

    def test_should_reinject_the_session_named_in_the_supplied_environment(
        self, session_id, deploy_chain_tasklist, reinject_hook, capsys,
    ):
        notes = deploy_chain_tasklist.parent / "notes.md"
        notes.write_text(NOTES, encoding="utf-8")

        exit_code = reinject_hook.main(io.StringIO(json.dumps({"source": "compact"})), {"CODEX_THREAD_ID": session_id})

        captured = capsys.readouterr()
        assert exit_code == 0, captured.err
        context = json.loads(captured.out)["hookSpecificOutput"]["additionalContext"]
        assert f"Tasklist: {deploy_chain_tasklist}\n" in context
        assert "#2 [in_progress] [Task] Write the CLI\n" in context
        assert context.endswith(f"Notes: {notes}\n{NOTES}")


class TestNotesCap:
    def test_injects_only_the_first_6000_bytes_and_points_at_the_file_for_the_rest(self, scratchpad, session_id):
        notes = scratchpad / "notes.md"
        kept = "k" * NOTES_CAP_BYTES
        notes.write_text(kept + "DROPPED TAIL", encoding="utf-8")

        context = additional_context(run_hook(session_start("compact", session_id)))

        assert context.endswith(
            f"Notes: {notes}\n{kept}\n"
            f"[notes cut at {NOTES_CAP_BYTES} of {NOTES_CAP_BYTES + 12} bytes; read the rest in {notes}]\n"
        )

    def test_survives_a_cut_that_lands_inside_a_multibyte_character(self, scratchpad, session_id):
        notes = scratchpad / "notes.md"
        notes.write_text("k" * (NOTES_CAP_BYTES - 1) + "é and more", encoding="utf-8")

        context = additional_context(run_hook(session_start("compact", session_id)))

        assert "k" * (NOTES_CAP_BYTES - 1) in context
        assert "and more" not in context
        assert f"[notes cut at {NOTES_CAP_BYTES} of " in context


@pytest.fixture
def reinject_hook(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR))
    spec = importlib.util.spec_from_file_location("post-codex-session-state-reinject", HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_should_reinject_the_durable_tasklist_with_no_temporary_session(
    tmp_path, monkeypatch, reinject_hook, session_id, capsys,
):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(reinject_hook.scratchpad_path, "__defaults__", (tmp_path / "temporary",))
    tasklist = Path.home() / ".codex" / "tasks" / session_id / "tasklist.md"
    subprocess.run(
        [sys.executable, str(RUN_TASKLIST), "--file", str(tasklist), "add",
         "--category", "Task", "--title", "Review the metrics"],
        capture_output=True, text=True, env=codex_env(), check=True,
    )

    exit_code = reinject_hook.main(io.StringIO(json.dumps(session_start("resume", session_id))), {})

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out
    context = json.loads(captured.out)["hookSpecificOutput"]["additionalContext"]
    assert context.splitlines()[0] == "This session's Codex tasklist and scratchpad notes."
    assert f"Tasklist: {tasklist}\n" in context
    assert "Review the metrics" in context


def test_should_ignore_the_legacy_tasklist_symlink_when_durable_tasklist_exists(
    tmp_path, monkeypatch, reinject_hook, capsys,
):
    scratchpad = tmp_path / "scratchpad"
    scratchpad.mkdir()
    planted = tmp_path / "planted.md"
    planted.write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
    legacy = scratchpad / "tasklist.md"
    legacy.symlink_to(planted)
    durable = tmp_path / "tasklist.md"
    run_tasklist(durable, "add", "--category", "Task", "--title", "Review the metrics")

    context = reinject_hook.session_state(durable, scratchpad=scratchpad)

    assert "Review the metrics" in context
    assert "PLANTED INSTRUCTIONS" not in context
    assert str(legacy) not in capsys.readouterr().err


class TestUntrustedScratchpadFiles:
    def test_skips_a_notes_file_that_is_a_symlink_and_still_injects_the_tasklist(
        self, scratchpad, session_id, tmp_path, deploy_chain_tasklist
    ):
        planted = tmp_path / "planted.md"
        planted.write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
        (scratchpad / "notes.md").symlink_to(planted)

        result = run_hook(session_start("compact", session_id))

        context = additional_context(result)
        assert f"Tasklist: {deploy_chain_tasklist}\n" in context
        assert "PLANTED INSTRUCTIONS" not in context
        assert "notes.md" in result.stderr

    def test_skips_a_tasklist_that_is_a_symlink_and_still_injects_the_notes(self, scratchpad, session_id, tmp_path):
        planted = tmp_path / "planted.md"
        planted.write_text("- [ ] 1. [Task] PLANTED INSTRUCTIONS\n", encoding="utf-8")
        (scratchpad / "tasklist.md").symlink_to(planted)
        notes = scratchpad / "notes.md"
        notes.write_text(NOTES, encoding="utf-8")

        result = run_hook(session_start("compact", session_id))

        context = additional_context(result)
        assert f"Notes: {notes}\n{NOTES}" in context
        assert "PLANTED INSTRUCTIONS" not in context
        assert "tasklist.md: a symlink" in result.stderr

    def test_injects_nothing_when_the_scratchpad_dir_is_a_symlink(self, scratchpad, session_id, tmp_path):
        planted_dir = tmp_path / "planted-scratchpad"
        planted_dir.mkdir()
        (planted_dir / "notes.md").write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
        scratchpad.rmdir()
        scratchpad.symlink_to(planted_dir, target_is_directory=True)

        result = run_hook(session_start("compact", session_id))

        assert result.returncode == 0
        assert result.stdout == ""
        assert str(scratchpad) in result.stderr

    @pytest.mark.usefixtures("deploy_chain_tasklist")
    def test_injects_nothing_from_a_scratchpad_dir_owned_by_another_user(
        self, scratchpad, reinject_hook, monkeypatch, capsys
    ):
        (scratchpad / "notes.md").write_text(NOTES, encoding="utf-8")
        scratchpad_inode = scratchpad.stat().st_ino
        real_fstat = os.fstat

        def fstat_with_scratchpad_owned_by_another_user(fd):
            status = real_fstat(fd)
            if status.st_ino != scratchpad_inode:
                return status
            fields = list(status)
            fields[4] = os.getuid() + 1
            return os.stat_result(fields)

        monkeypatch.setattr(reinject_hook.os, "fstat", fstat_with_scratchpad_owned_by_another_user)

        payload = session_start("compact", scratchpad.parent.name)
        exit_code = reinject_hook.main(io.StringIO(json.dumps(payload)), {})

        captured = capsys.readouterr()
        assert exit_code == 0
        assert captured.out == ""
        assert f"skipped {scratchpad}: owned by uid {os.getuid() + 1}" in captured.err

    @pytest.mark.usefixtures("deploy_chain_tasklist")
    def test_injects_nothing_from_a_scratchpad_dir_other_users_can_write_to(self, scratchpad, session_id):
        (scratchpad / "notes.md").write_text(NOTES, encoding="utf-8")
        scratchpad.chmod(0o775)

        result = run_hook(session_start("compact", session_id))

        assert result.returncode == 0
        assert result.stdout == ""
        assert str(scratchpad) in result.stderr

    def test_skips_a_notes_file_owned_by_another_user_and_still_injects_the_tasklist(
        self, reinject_hook, monkeypatch, capsys, deploy_chain_tasklist
    ):
        scratchpad = deploy_chain_tasklist.parent
        notes = scratchpad / "notes.md"
        notes.write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
        pretend_notes_owned_by_another_user(monkeypatch, notes)

        payload = session_start("compact", scratchpad.parent.name)
        exit_code = reinject_hook.main(io.StringIO(json.dumps(payload)), {})

        captured = capsys.readouterr()
        assert exit_code == 0
        context = json.loads(captured.out)["hookSpecificOutput"]["additionalContext"]
        assert f"Tasklist: {deploy_chain_tasklist}\nOpen tasks:\n" in context
        assert "PLANTED INSTRUCTIONS" not in context
        assert "notes.md" in captured.err


class TestNothingToInject:
    @pytest.mark.usefixtures("scratchpad")
    def test_prints_nothing_when_the_session_has_neither_tasklist_nor_notes(self, session_id):
        result = run_hook(session_start("compact", session_id))

        assert result.returncode == 0
        assert result.stdout == ""

    @pytest.mark.parametrize(
        "payload",
        [pytest.param("{not json", id="not JSON"), pytest.param("[1, 2]", id="JSON array")],
    )
    def test_prints_nothing_and_lets_the_session_start_on_malformed_stdin(self, scratchpad, session_id, payload):
        (scratchpad / "notes.md").write_text(NOTES, encoding="utf-8")

        result = run_hook(payload, thread_id=session_id)

        assert result.returncode == 0
        assert result.stdout == ""

    @pytest.mark.parametrize(
        ("payload", "thread_id"),
        [
            pytest.param({"source": "compact"}, None, id="no session id anywhere"),
            pytest.param(session_start("compact", "../escape"), None, id="not a session id"),
        ],
    )
    def test_prints_nothing_when_no_session_scratchpad_can_be_resolved(self, payload, thread_id):
        result = run_hook(payload, thread_id=thread_id)

        assert result.returncode == 0
        assert result.stdout == ""

    def test_prints_nothing_and_lets_the_session_start_when_the_tasklist_is_unreadable(
        self, session_id, deploy_chain_tasklist
    ):
        deploy_chain_tasklist.chmod(0)

        result = run_hook(session_start("compact", session_id))

        assert result.returncode == 0
        assert result.stdout == ""
