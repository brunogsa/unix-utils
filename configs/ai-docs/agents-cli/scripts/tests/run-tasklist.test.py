import errno
import fcntl
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
from functools import partial
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS_DIR = SCRIPTS_DIR.parent if SCRIPTS_DIR.name == "mutants" else SCRIPTS_DIR
SCRIPT = SCRIPTS_DIR / "run-tasklist.py"
SUBPROCESS_SCRIPT = CHECKOUT_SCRIPTS_DIR / SCRIPT.name

THREAD_ID = "019b3c52-7e1a-7d44-8f0b-2c6a91d4e5f3"

LOCK_WAIT_SECONDS = 0.5


def _env(thread_id=None):
    env = {key: value for key, value in os.environ.items() if key != "CODEX_THREAD_ID"}
    if thread_id is not None:
        env["CODEX_THREAD_ID"] = thread_id
    return env


def _run(tasklist, *args, thread_id=None, separate_process=False):
    file_args = ["--file", str(tasklist)] if tasklist is not None else []
    if not separate_process:
        return run_python_cli(SUBPROCESS_SCRIPT, *file_args, *args, env=_env(thread_id))
    return subprocess.run(
        [sys.executable, str(SUBPROCESS_SCRIPT), *file_args, *args],
        capture_output=True,
        text=True,
        env=_env(thread_id),
    )


def _add(tasklist, title, *extra, run=_run):
    completed = run(tasklist, "add", "--category", "Task", "--title", title, *extra)
    assert completed.returncode == 0, completed.stderr
    return completed


def _build_deploy_chain(tasklist):
    _add(tasklist, "Build the parser")
    _add(tasklist, "Write the CLI", "--blocked-by", "1")
    _add(tasklist, "Deploy", "--blocked-by", "1,2")


class TestAdd:
    def test_should_create_the_missing_tasklist_with_a_canonical_entry(self, tmp_path):
        tasklist = tmp_path / "scratchpad" / "tasklist.md"
        tasklist.parent.mkdir()

        completed = _run(
            tasklist, "add", "--category", "Harness", "--priority", "Important",
            "--title", "Own the tasklist format", "--completion", "the CLI writes every entry",
            separate_process=True,
        )

        assert completed.returncode == 0, completed.stderr
        assert tasklist.read_text(encoding="utf-8") == (
            "<!-- tasklist last-id: 1 -->\n\n"
            "<!-- tasklist progress -->\n"
            "## Progress\n\n"
            "**Tasks** 0 completed · 0 in progress · 1 pending · 0 canceled\n"
            "<!-- /tasklist progress -->\n\n"
            "### 1. [#1][Harness][Important] Own the tasklist format\n\n"
            "**Status**: pending\n\n"
            "Completion: the CLI writes every entry\n"
        )

    def test_should_print_the_new_id_and_the_open_tasks_with_blocked_ones_marked(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")

        completed = _add(tasklist, "Write the CLI", "--blocked-by", "1")

        assert completed.stdout == (
            "added #2\n"
            "#1 [pending] [Task] Build the parser\n"
            "#2 [pending] [Task] Write the CLI 🔒 blocked by #1\n"
        )

    def test_should_refuse_a_prerequisite_that_is_not_in_the_tasklist(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")
        before = tasklist.read_text(encoding="utf-8")

        completed = _run(tasklist, "add", "--category", "Task", "--title", "Deploy", "--blocked-by", "7")

        assert completed.returncode == 2
        assert "#7" in completed.stderr
        assert tasklist.read_text(encoding="utf-8") == before

    @pytest.mark.parametrize(
        "field_args",
        [
            pytest.param(["--title", "Build\n### 9. [#9][Task] Injected"], id="title"),
            pytest.param(["--title", "Build", "--completion", "line one\nline two"], id="completion"),
        ],
    )
    def test_should_refuse_text_that_spans_more_than_one_line(self, tmp_path, field_args):
        tasklist = tmp_path / "tasklist.md"

        completed = _run(tasklist, "add", "--category", "Task", *field_args)

        assert completed.returncode == 2
        assert not tasklist.exists()


class TestStatusChanges:
    @pytest.mark.parametrize(
        ("command", "heading", "status"),
        [
            pytest.param("start", "### ◼ 1. [#1][Task] Build the parser", "in_progress", id="start"),
            pytest.param("done", "### ✓ 1. [#1][Task] Build the parser", "completed", id="done"),
            pytest.param("cancel", "### ✓ 1. [#1][Task] Build the parser", "canceled", id="cancel"),
        ],
    )
    def test_should_rewrite_the_status_and_heading_mark(self, tmp_path, command, heading, status):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")

        completed = _run(tasklist, command, "1")

        assert completed.returncode == 0, completed.stderr
        assert f"{heading}\n\n**Status**: {status}\n" in tasklist.read_text(encoding="utf-8")

    @pytest.mark.parametrize("command", ["done", "cancel"])
    def test_should_release_the_dependent_once_its_prerequisite_is_done_or_canceled(self, tmp_path, command):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")
        _add(tasklist, "Write the CLI", "--blocked-by", "1")

        completed = _run(tasklist, command, "1")

        assert completed.stdout == "#2 [pending] [Task] Write the CLI\n"
        assert "### 2. [#2][Task] Write the CLI" in tasklist.read_text(encoding="utf-8")

    def test_should_exit_2_naming_an_id_that_is_not_in_the_tasklist(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")

        completed = _run(tasklist, "done", "9")

        assert completed.returncode == 2
        assert "#9" in completed.stderr


class TestDrop:
    def test_should_delete_the_entry_and_remove_its_id_from_every_blocked_by(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _build_deploy_chain(tasklist)

        completed = _run(tasklist, "drop", "1")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == (
            "#2 [pending] [Task] Write the CLI\n"
            "#3 [pending] [Task] Deploy 🔒 blocked by #2\n"
        )
        markdown = tasklist.read_text(encoding="utf-8")
        assert "Build the parser" not in markdown
        assert "**Blocked by**: #2\n" in markdown

    def test_should_give_the_next_task_a_fresh_id_after_the_highest_was_dropped(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _build_deploy_chain(tasklist)
        _run(tasklist, "drop", "3")

        completed = _add(tasklist, "Monitor")

        assert completed.stdout.splitlines()[0] == "added #4"


class TestBlockAndEdit:
    def test_should_add_prerequisites_to_the_ones_already_listed(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")
        _add(tasklist, "Write the CLI")
        _add(tasklist, "Deploy", "--blocked-by", "1")

        completed = _run(tasklist, "block", "3", "--by", "2")

        assert completed.returncode == 0, completed.stderr
        assert "### 🔒 3. [#3][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #1, #2\n" in (
            tasklist.read_text(encoding="utf-8")
        )

    def test_should_retitle_a_task_keeping_its_id_and_category(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")

        completed = _run(tasklist, "edit", "1", "--title", "Build the strict parser")

        assert completed.stdout == "#1 [pending] [Task] Build the strict parser\n"

    def test_should_refuse_to_retitle_a_hand_written_heading_whose_label_is_never_closed(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        tasklist.write_text("### 1. [Task Build the parser\n\n**Status**: pending\n", encoding="utf-8")

        completed = _run(tasklist, "edit", "1", "--title", "Build the strict parser")

        assert completed.returncode == 2
        assert "1. [Task Build the parser" in completed.stderr
        assert tasklist.read_text(encoding="utf-8") == "### 1. [Task Build the parser\n\n**Status**: pending\n"


class TestList:
    def test_should_list_a_hand_written_heading_whose_label_is_never_closed_by_its_raw_text(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        tasklist.write_text("### 1. [Task Build the parser\n\n**Status**: pending\n", encoding="utf-8")

        completed = _run(tasklist, "list")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "#1 [pending] [Task Build the parser\n"

    def test_should_list_every_task_by_default_and_only_unfinished_ones_with_open(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _build_deploy_chain(tasklist)
        _run(tasklist, "done", "1")
        _run(tasklist, "start", "2")

        every_task = _run(tasklist, "list")
        open_tasks = _run(tasklist, "list", "--open")

        assert every_task.stdout == (
            "#1 [completed] [Task] Build the parser\n"
            "#2 [in_progress] [Task] Write the CLI\n"
            "#3 [pending] [Task] Deploy 🔒 blocked by #2\n"
        )
        assert open_tasks.stdout == (
            "#2 [in_progress] [Task] Write the CLI\n"
            "#3 [pending] [Task] Deploy 🔒 blocked by #2\n"
        )


class TestValidate:
    def test_should_exit_1_listing_each_problem(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        tasklist.write_text(
            "### ✅ 1. [#1][Task] Rename the reviewer agent\n\n**Status**: completed\n\n"
            "### ◼ 2. [#2][Reminder] Address comments\n\n**Status**: complete\n",
            encoding="utf-8",
        )

        completed = _run(tasklist, "validate")

        assert completed.returncode == 1
        assert completed.stdout == (
            "line 1: unknown heading mark '✅' (expected ✓, ◼, 🔒 or none)\n"
            "line 7: unknown status 'complete' (expected pending, in_progress, completed or canceled)\n"
        )

    def test_should_exit_0_on_a_tasklist_the_cli_wrote(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _build_deploy_chain(tasklist)
        _run(tasklist, "cancel", "1")

        completed = _run(tasklist, "validate")

        assert completed.returncode == 0, completed.stdout


class TestFileResolution:
    def test_should_resolve_the_durable_tasklist_from_the_codex_thread_id(
        self, durable_tasklist, run_tasklist_in_process,
    ):
        completed = run_tasklist_in_process(None, "path")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == f"{durable_tasklist}\n"

    def test_should_keep_default_tasks_after_the_temporary_session_disappears(
        self, durable_tasklist, legacy_tasklist, run_tasklist_in_process,
    ):
        _add(None, "Review the metrics", run=run_tasklist_in_process)

        if legacy_tasklist.parent.exists():
            legacy_tasklist.parent.rename(legacy_tasklist.parent.with_name("discarded-scratchpad"))
        completed = run_tasklist_in_process(None, "list")

        assert completed.returncode == 0, completed.stderr
        assert "Review the metrics" in completed.stdout
        assert durable_tasklist.is_file()

    def test_should_copy_a_trusted_legacy_tasklist_to_durable_storage_without_edits(
        self, legacy_tasklist, durable_tasklist, run_tasklist_in_process,
    ):
        _add(legacy_tasklist, "Review the metrics", run=run_tasklist_in_process)
        completed = run_tasklist_in_process(
            legacy_tasklist, "progress", "--done", "baseline captured",
            "--remaining", "mutation", "--next", "replay",
        )
        assert completed.returncode == 0, completed.stderr
        original = legacy_tasklist.read_bytes()

        completed = run_tasklist_in_process(None, "path")

        assert completed.returncode == 0, completed.stderr
        assert durable_tasklist.is_file()
        assert durable_tasklist.read_bytes() == original
        assert legacy_tasklist.read_bytes() == original

    def test_should_prefer_the_durable_tasklist_when_a_legacy_copy_also_exists(
        self, legacy_tasklist, durable_tasklist, run_tasklist_in_process,
    ):
        _add(durable_tasklist, "Current open task", run=run_tasklist_in_process)
        _add(legacy_tasklist, "Old open task", run=run_tasklist_in_process)

        completed = run_tasklist_in_process(None, "list")

        assert completed.returncode == 0, completed.stderr
        assert "Current open task" in completed.stdout
        assert "Old open task" not in completed.stdout

    def test_should_ignore_a_legacy_tasklist_symlink_when_resolving_durable_tasks(
        self, legacy_tasklist, durable_tasklist, tmp_path, run_tasklist_in_process,
    ):
        outside = tmp_path / "outside.md"
        _add(outside, "Planted task", run=run_tasklist_in_process)
        legacy_tasklist.parent.mkdir(parents=True)
        legacy_tasklist.symlink_to(outside)

        completed = run_tasklist_in_process(None, "list")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "no tasks\n"
        assert not durable_tasklist.is_file()

    @pytest.mark.parametrize(
        "thread_id",
        [pytest.param(None, id="unset"), pytest.param("../escape", id="not a session id")],
    )
    def test_should_exit_2_with_one_line_when_no_session_tasklist_can_be_resolved(self, thread_id):
        completed = _run(None, "list", thread_id=thread_id, separate_process=True)

        assert completed.returncode == 2
        assert completed.stdout == ""
        assert len(completed.stderr.splitlines()) == 1
        assert "CODEX_THREAD_ID" in completed.stderr


@pytest.fixture
def tasklist_module(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR))
    spec = importlib.util.spec_from_file_location("run-tasklist", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run_tasklist_in_process(tasklist_module, capsys):
    def run(tasklist, *args):
        argv = [*args] if tasklist is None else ["--file", str(tasklist), *args]
        returncode = tasklist_module.main(argv)
        captured = capsys.readouterr()
        return subprocess.CompletedProcess(argv, returncode, captured.out, captured.err)

    return run


@pytest.fixture
def legacy_tasklist(tmp_path, monkeypatch, tasklist_module):
    from codex_scratchpad import scratchpad_path

    temporary_root = tmp_path / "temporary"
    tasklist_at_root = partial(scratchpad_path, root=temporary_root)
    monkeypatch.setattr(tasklist_module, "scratchpad_path", tasklist_at_root)
    return temporary_root / THREAD_ID / "scratchpad" / "tasklist.md"


@pytest.fixture
def durable_tasklist(tmp_path, monkeypatch, legacy_tasklist):
    monkeypatch.setenv("CODEX_THREAD_ID", THREAD_ID)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    return tmp_path / "home" / ".codex" / "tasks" / THREAD_ID / "tasklist.md"


def test_session_storage_is_private_while_explicit_paths_follow_the_umask(
    tmp_path, durable_tasklist, run_tasklist_in_process,
):
    explicit = tmp_path / "reports" / "tasklist.md"
    previous_umask = os.umask(0o022)
    try:
        _add(None, "Review private work", run=run_tasklist_in_process)
        _add(explicit, "Publish reports", run=run_tasklist_in_process)
    finally:
        os.umask(previous_umask)

    assert durable_tasklist.parent.stat().st_mode & 0o777 == 0o700
    assert explicit.parent.stat().st_mode & 0o777 == 0o755


class TestProgress:
    def test_help_explains_the_purpose_of_progress(self, tasklist_module, capsys):
        with pytest.raises(SystemExit) as exit_info:
            tasklist_module.main(["--help"])

        assert exit_info.value.code == 0
        help_text = " ".join(capsys.readouterr().out.split()).casefold()
        assert "progress record verified work, remaining work, and the next action" in help_text

    @pytest.mark.parametrize("omitted", ["done", "remaining", "next"])
    def test_requires_every_progress_field(self, tmp_path, tasklist_module, capsys, omitted):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")
        before = tasklist.read_bytes()
        fields = {"done": "Parser passed", "remaining": "Documentation", "next": "Write the example"}
        flags = [argument for name, text in fields.items() if name != omitted for argument in (f"--{name}", text)]

        with pytest.raises(SystemExit) as exit_info:
            tasklist_module.main(["--file", str(tasklist), "progress", *flags])

        assert exit_info.value.code == 2
        assert f"required: --{omitted}" in capsys.readouterr().err
        assert tasklist.read_bytes() == before

    def test_should_count_legacy_states_on_mutation_and_keep_the_task_body(
        self, tmp_path, run_tasklist_in_process,
    ):
        tasklist = tmp_path / "tasklist.md"
        tasklist.write_text(
            "<!-- tasklist last-id: 8 -->\n\n"
            "## Notes\n\nReview whenever the test suite passes.\n\n"
            "### 1. [Task] Prepare reports\n\n**Status**: done\n\n"
            "### 2. [Task] Review reports\n\n**Status**: CANCELED\n\n"
            "### 3. [Task] Send reports\n\n**Status**: in progress\n\n"
            "### 4. [Task] Archive reports\n\nSee [notes](notes.md).\n\n"
            "### 5. [Task] Audit reports\n\n**Status**: waiting\n",
            encoding="utf-8",
        )

        _add(tasklist, "Organize reports", run=run_tasklist_in_process)

        saved = tasklist.read_text(encoding="utf-8")
        assert saved.startswith("<!-- tasklist last-id: 9 -->\n\n<!-- tasklist progress -->\n## Progress\n")
        assert "**Tasks** 1 completed · 1 in progress · 2 pending · 1 canceled · 1 unknown" in saved
        assert "## Notes\n\nReview whenever the test suite passes.\n" in saved
        assert "### 4. [Task] Archive reports\n\nSee [notes](notes.md).\n" in saved

    def test_should_preserve_the_checkpoint_and_refresh_counts_across_mutations(
        self, tmp_path, run_tasklist_in_process,
    ):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser", "--completion", "Parser accepts imports", run=run_tasklist_in_process)
        _add(tasklist, "Run the tests", run=run_tasklist_in_process)

        saved_checkpoint = run_tasklist_in_process(
            tasklist, "progress", "--done", "Parser cases passed in [pytest](pytest.log)",
            "--remaining", "Review and publish the report", "--next", "Run the integration test",
        )
        assert saved_checkpoint.returncode == 0, saved_checkpoint.stderr
        _add(tasklist, "Publish the first draft", run=run_tasklist_in_process)
        for command in [("start", "2"), ("done", "1"), ("edit", "2", "--title", "Verify imports"),
                        ("cancel", "3"), ("drop", "3")]:
            result = run_tasklist_in_process(tasklist, *command)
            assert result.returncode == 0, result.stderr

        saved = tasklist.read_text(encoding="utf-8")
        assert saved.count("## Progress\n") == 1
        assert "**Tasks** 1 completed · 1 in progress · 0 pending · 0 canceled" in saved
        assert "**Verified** Parser cases passed in [pytest](pytest.log)" in saved
        assert "**Remaining** Review and publish the report" in saved
        assert "**Next** Run the integration test" in saved
        assert "Completion: Parser accepts imports" in saved
        assert "### ◼ 2. [#2][Task] Verify imports" in saved

        updated = run_tasklist_in_process(
            tasklist, "progress", "--done", "Integration test passed",
            "--remaining", "Publish the report", "--next", "Upload the report",
        )
        assert updated.returncode == 0, updated.stderr
        revised = tasklist.read_text(encoding="utf-8")
        assert revised.count("## Progress\n") == 1
        assert "**Verified** Integration test passed" in revised
        assert "Parser cases passed" not in revised

    @pytest.mark.parametrize(
        "invalid_checkpoint",
        [
            ("done", "first\nsecond", "must fit on one line"),
            ("remaining", "first\rsecond", "must fit on one line"),
            ("next", "   ", "must not be empty"),
        ],
    )
    def test_should_reject_invalid_checkpoint_fields_without_changing_the_tasklist(
        self, tmp_path, run_tasklist_in_process, invalid_checkpoint,
    ):
        field, value, message = invalid_checkpoint
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")
        before = tasklist.read_text(encoding="utf-8")
        fields = {"done": "Parser passed", "remaining": "Documentation", "next": "Write the example"}
        fields[field] = value
        flags = [argument for name, text in fields.items() for argument in (f"--{name}", text)]

        result = run_tasklist_in_process(tasklist, "progress", *flags)

        assert result.returncode == 2
        assert f"{field} {message}" in result.stderr
        assert tasklist.read_text(encoding="utf-8") == before


class TestAtomicWrite:
    def test_should_replace_tasklist_even_when_system_temp_is_on_another_filesystem(
        self, tmp_path, monkeypatch, run_tasklist_in_process,
    ):
        tasklist = tmp_path / "tasklist.md"
        temp_directory = tmp_path / "system-temp"
        temp_directory.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(temp_directory))
        replace = os.replace

        def replace_on_same_filesystem(source, target):
            if Path(source).parent != Path(target).parent:
                raise OSError(errno.EXDEV, "Cross-device link")
            return replace(source, target)

        monkeypatch.setattr(os, "replace", replace_on_same_filesystem)
        _add(tasklist, "Build the parser", run=run_tasklist_in_process)

        assert "Build the parser" in tasklist.read_text(encoding="utf-8")

    def test_should_replace_the_file_so_an_open_reader_keeps_the_previous_content(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")
        before = tasklist.read_text(encoding="utf-8")

        with tasklist.open(encoding="utf-8") as reader:
            _run(tasklist, "done", "1", separate_process=True)
            seen_by_reader = reader.read()

        assert seen_by_reader == before
        assert "**Status**: completed" in tasklist.read_text(encoding="utf-8")

    def test_should_wait_for_the_sidecar_lock_before_writing(self, tmp_path):
        tasklist = tmp_path / "tasklist.md"
        _add(tasklist, "Build the parser")
        lock_path = tmp_path / "tasklist.md.lock"

        with lock_path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            writer = subprocess.Popen(
                [sys.executable, str(SUBPROCESS_SCRIPT), "--file", str(tasklist), "done", "1"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=_env(),
            )
            time.sleep(LOCK_WAIT_SECONDS)
            waited_for_lock = writer.poll() is None
            unchanged_while_locked = "**Status**: pending" in tasklist.read_text(encoding="utf-8")
            fcntl.flock(lock, fcntl.LOCK_UN)
        writer.communicate(timeout=10)

        assert waited_for_lock and unchanged_while_locked
        assert writer.returncode == 0
        assert "**Status**: completed" in tasklist.read_text(encoding="utf-8")
