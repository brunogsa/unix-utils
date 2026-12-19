import importlib.util
import json
import subprocess
import sys
from functools import partial
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT = SCRIPTS / "export-open-scouts.py"

SESSION_ID = "9a8c27c7-aaac-46a0-bb96-30246519abc7"


def _write_task(tasks_root, task_id, subject, status="pending", description=""):
    session_dir = tasks_root / SESSION_ID
    session_dir.mkdir(parents=True, exist_ok=True)
    task = {
        "id": task_id,
        "subject": subject,
        "description": description,
        "status": status,
        "blocks": [],
        "blockedBy": [],
    }
    (session_dir / f"{task_id}.json").write_text(json.dumps(task), encoding="utf-8")


def _scout_subject(task_id, title):
    return f" {task_id}. [#{task_id}][Scout] {title}"


def _arguments(tasks_root, out_path, *, vendor=None, session_id=SESSION_ID):
    vendor_args = ["--vendor", vendor] if vendor else []
    root_args = [] if tasks_root is None else ["--tasks-root", str(tasks_root)]
    return [*vendor_args, *root_args, session_id, str(out_path)]


def _run(tasks_root, out_path, *, vendor=None):
    arguments = _arguments(tasks_root, out_path, vendor=vendor)
    return subprocess.run(
        [sys.executable, str(CHECKOUT_SCRIPTS / SCRIPT.name), *arguments],
        capture_output=True,
        text=True,
    )


@pytest.fixture
def run_export(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("export-open-scouts", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def run(tasks_root, out_path, *, vendor=None, session_id=SESSION_ID, scratch_root=None):
        if scratch_root is not None:
            monkeypatch.setattr(module, 'scratchpad_path', partial(module.scratchpad_path, root=scratch_root))
        arguments = _arguments(tasks_root, out_path, vendor=vendor, session_id=session_id)
        command = [str(SCRIPT), *arguments]
        monkeypatch.setattr(sys, "argv", command)
        try:
            module.main()
        except SystemExit as error:
            assert isinstance(error.code, int)
            returncode = error.code
        else:
            returncode = 0
        captured = capsys.readouterr()
        return subprocess.CompletedProcess(command, returncode, captured.out, captured.err)

    return run


def _section_headings(out_path):
    return [
        line
        for line in out_path.read_text(encoding="utf-8").splitlines()
        if line.startswith("## ")
    ]


class TestScoutsExported:
    def test_should_write_utf8_for_an_accented_scout_when_the_default_encoding_is_ascii(
        self, tmp_path, monkeypatch, run_export
    ):
        tasks_root = tmp_path / "tasks"
        _write_task(
            tasks_root,
            "7",
            _scout_subject("7", "Corrigir conciliação de pagamentos"),
            description="Reproduzir a divergência no relatório.",
        )
        out_path = tmp_path / "open-scouts.md"
        write_text = Path.write_text

        def write_text_with_ascii_default(path, data, encoding=None, **options):
            if path == out_path and encoding is None:
                encoding = "ascii"
            return write_text(path, data, encoding=encoding, **options)

        monkeypatch.setattr(Path, "write_text", write_text_with_ascii_default)

        completed = run_export(tasks_root, out_path)

        assert completed.returncode == 0, completed.stderr
        assert out_path.read_bytes() == (
            "## #7 [Scout] Corrigir conciliação de pagamentos\n\n"
            "Reproduzir a divergência no relatório.\n"
        ).encode("utf-8")

    def test_should_export_only_pending_scouts_leaving_out_in_progress_completed_and_deleted_ones(
        self, tmp_path, run_export
    ):
        tasks_root = tmp_path / "tasks"
        _write_task(tasks_root, "3", _scout_subject("3", "Stale retry comment"))
        _write_task(
            tasks_root,
            "4",
            _scout_subject("4", "Dead config key"),
            status="in_progress",
        )
        _write_task(
            tasks_root,
            "5",
            _scout_subject("5", "Unused mock"),
            status="completed",
        )
        _write_task(
            tasks_root,
            "6",
            _scout_subject("6", "Lint gap in parser"),
            status="deleted",
        )
        out_path = tmp_path / "open-scouts.md"

        completed = run_export(tasks_root, out_path)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "1\n"
        assert _section_headings(out_path) == [
            "## #3 [Scout] Stale retry comment",
        ]

    def test_should_leave_out_an_open_task_whose_subject_is_not_marked_scout(
        self, tmp_path
    ):
        tasks_root = tmp_path / "tasks"
        _write_task(tasks_root, "7", " 7. [#7][Task] Add the scout leg")
        _write_task(tasks_root, "8", _scout_subject("8", "Flaky NSB spec"))
        out_path = tmp_path / "open-scouts.md"

        completed = _run(tasks_root, out_path)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "1\n"
        assert _section_headings(out_path) == ["## #8 [Scout] Flaky NSB spec"]

    def test_should_order_scouts_by_numeric_task_id_so_task_10_follows_task_9(
        self, tmp_path
    ):
        tasks_root = tmp_path / "tasks"
        _write_task(tasks_root, "10", _scout_subject("10", "Tenth scout"))
        _write_task(tasks_root, "9", _scout_subject("9", "Ninth scout"))
        _write_task(tasks_root, "2", _scout_subject("2", "Second scout"))
        out_path = tmp_path / "open-scouts.md"

        completed = _run(tasks_root, out_path)

        assert completed.returncode == 0, completed.stderr
        assert _section_headings(out_path) == [
            "## #2 [Scout] Second scout",
            "## #9 [Scout] Ninth scout",
            "## #10 [Scout] Tenth scout",
        ]

    def test_should_write_each_scout_as_a_section_headed_by_its_id_and_subject_without_the_task_list_prefix_with_its_description_below(
        self, tmp_path
    ):
        tasks_root = tmp_path / "tasks"
        _write_task(
            tasks_root,
            "43",
            " 43. [#43][Scout] Flaky: NSB skip-list spec throws on a random SKU",
            description="Failed once in a 3864-test run. Prior: fix - pin the fixture.",
        )
        out_path = tmp_path / "open-scouts.md"

        completed = _run(tasks_root, out_path)

        assert completed.returncode == 0, completed.stderr
        assert out_path.read_text(encoding="utf-8") == (
            "## #43 [Scout] Flaky: NSB skip-list spec throws on a random SKU\n"
            "\n"
            "Failed once in a 3864-test run. Prior: fix - pin the fixture.\n"
        )


class TestNothingToExport:
    @pytest.mark.parametrize(
        "has_session_dir",
        [True, False],
        ids=["session-with-no-open-scout", "session-with-no-task-directory"],
    )
    def test_should_print_0_and_write_no_file_when_no_open_scout_exists(
        self, tmp_path, has_session_dir, run_export
    ):
        tasks_root = tmp_path / "tasks"
        if has_session_dir:
            _write_task(
                tasks_root,
                "5",
                _scout_subject("5", "Unused mock"),
                status="completed",
            )
        out_path = tmp_path / "open-scouts.md"

        completed = run_export(tasks_root, out_path)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "0\n"
        assert not out_path.exists()


    def test_should_print_0_and_write_no_file_when_the_only_scout_is_in_progress_because_someone_is_already_fixing_it(
        self, tmp_path
    ):
        tasks_root = tmp_path / "tasks"
        _write_task(
            tasks_root,
            "4",
            _scout_subject("4", "Dead config key"),
            status="in_progress",
        )
        out_path = tmp_path / "open-scouts.md"

        completed = _run(tasks_root, out_path)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "0\n"
        assert not out_path.exists()


def test_reports_write_failure_when_export_path_is_a_directory(tmp_path, run_export):
    tasks_root = tmp_path / "tasks"
    _write_task(tasks_root, "3", _scout_subject("3", "Stale retry comment"))
    out_path = tmp_path / "open-scouts.md"
    out_path.mkdir()
    existing_file = out_path / "existing.md"
    existing_file.write_text("Keep this export.\n", encoding="utf-8")

    completed = run_export(tasks_root, out_path)

    assert completed.returncode == 1
    assert f"cannot write {out_path}:" in completed.stderr
    assert completed.stdout == ""
    assert existing_file.read_text(encoding="utf-8") == "Keep this export.\n"


class TestUnreadableTask:
    def test_should_exit_1_naming_the_malformed_task_file_and_write_no_file(
        self, tmp_path
    ):
        tasks_root = tmp_path / "tasks"
        _write_task(tasks_root, "3", _scout_subject("3", "Stale retry comment"))
        broken = tasks_root / SESSION_ID / "4.json"
        broken.write_text('{"id": "4", "subject": ', encoding="utf-8")
        out_path = tmp_path / "open-scouts.md"

        completed = _run(tasks_root, out_path)

        assert completed.returncode == 1
        assert str(broken) in completed.stderr
        assert completed.stdout == ""
        assert not out_path.exists()


def _write_codex_tasklist(tasks_root, markdown):
    scratchpad = tasks_root / SESSION_ID / "scratchpad"
    scratchpad.mkdir(parents=True)
    path = scratchpad / "tasklist.md"
    path.write_text(markdown, encoding="utf-8")
    return path


class TestCodexTasklist:
    def test_rejects_an_invalid_session_id(self, tmp_path, run_export):
        out_path = tmp_path / "open-scouts.md"

        completed = run_export(tmp_path, out_path, vendor="codex", session_id="invalid-session")

        assert completed.returncode == 2
        assert "expected a Codex session ID" in completed.stderr
        assert completed.stdout == ""
        assert not out_path.exists()

    @pytest.mark.parametrize("is_directory", [False, True], ids=["invalid-utf8", "directory"])
    def test_reports_an_unreadable_durable_tasklist(self, tmp_path, monkeypatch, run_export, is_directory):
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        tasklist = Path.home() / ".codex" / "tasks" / SESSION_ID / "tasklist.md"
        tasklist.parent.mkdir(parents=True)
        if is_directory:
            tasklist.mkdir()
        else:
            tasklist.write_bytes(b"# Tasklist\n\n\xff")
        out_path = tmp_path / "open-scouts.md"

        completed = run_export(None, out_path, vendor="codex")

        assert completed.returncode == 1
        assert f"cannot read tasklist for {SESSION_ID}:" in completed.stderr
        assert completed.stdout == ""
        assert not out_path.exists()

    def test_should_export_scouts_from_the_default_durable_tasklist(self, tmp_path, monkeypatch, run_export):
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        tasklist = Path.home() / ".codex" / "tasks" / SESSION_ID / "tasklist.md"
        tasklist.parent.mkdir(parents=True)
        tasklist.write_text(
            "### 4. [#4][Scout][Important] Pin the flaky fixture\n\n**Status**: pending\n",
            encoding="utf-8",
        )
        out_path = tmp_path / "open-scouts.md"

        completed = run_export(None, out_path, vendor="codex")

        assert completed.returncode == 0, completed.stderr
        assert _section_headings(out_path) == ["## #4 [Scout][Important] Pin the flaky fixture"]

    @pytest.mark.parametrize('default_root', [False, True])
    def test_reports_a_missing_codex_tasklist_instead_of_attempting_to_read_it(self, tmp_path, monkeypatch, run_export, default_root):
        monkeypatch.setattr(Path, 'home', lambda: tmp_path / 'home')
        scratch_root = tmp_path / 'scratch'
        scratch_root.mkdir()
        out_path = tmp_path / 'open-scouts.md'
        tasks_root = None if default_root else scratch_root
        expected = (Path.home() / '.codex' / 'tasks' / SESSION_ID / 'tasklist.md' if default_root
                    else scratch_root / SESSION_ID / 'scratchpad' / 'tasklist.md')

        completed = run_export(tasks_root, out_path, vendor='codex', scratch_root=scratch_root if default_root else None)

        assert completed.returncode == 3
        assert str(expected) in completed.stderr
        assert not out_path.exists()

    def test_exports_from_the_legacy_session_directory_when_durable_tasklist_is_absent(self, tmp_path, monkeypatch, run_export):
        monkeypatch.setattr(Path, 'home', lambda: tmp_path / 'home')
        scratch_root = tmp_path / 'scratch'
        _write_codex_tasklist(scratch_root, '### 4. [#4][Scout][Important] Pin the flaky fixture\n\n**Status**: pending\n')
        out_path = tmp_path / 'open-scouts.md'

        completed = run_export(None, out_path, vendor='codex', scratch_root=scratch_root)

        assert completed.returncode == 0, completed.stderr
        assert _section_headings(out_path) == ['## #4 [Scout][Important] Pin the flaky fixture']

    def test_should_export_pending_scouts_and_leave_the_tasklist_untouched(
        self, tmp_path, run_export
    ):
        source = (
            "# Tasklist\n\n"
            "### 10. [#10][Scout][Nit] Fix retry wording\n\n"
            "**Status**: pending\n\n"
            "Use the error message from the retry.\n\n"
            "### ◼ 4. [#4][Scout][Important] Work already underway\n\n"
            "**Status**: in_progress\n\n"
            "This belongs to another worker.\n\n"
            "### ✓ 5. [#5][Scout][Recommended] Fix already complete\n\n"
            "**Status**: completed\n\n"
            "### 2. [#2][Scout][Important] Fix test setup\n\n"
            "Confirm the missing fixture first.\n\n"
            "### 6. [#6][Task] Investigate [Scout] formatting\n"
        )
        tasks_root = tmp_path / "codex"
        tasklist = _write_codex_tasklist(tasks_root, source)
        out_path = tmp_path / "open-scouts.md"

        completed = run_export(tasks_root, out_path, vendor="codex")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "2\n"
        assert out_path.read_text(encoding="utf-8") == (
            "## #2 [Scout][Important] Fix test setup\n\n"
            "Confirm the missing fixture first.\n\n"
            "## #10 [Scout][Nit] Fix retry wording\n\n"
            "Use the error message from the retry.\n"
        )
        assert tasklist.read_text(encoding="utf-8") == source

    def test_should_leave_out_a_canceled_scout(self, tmp_path):
        tasks_root = tmp_path / "codex"
        _write_codex_tasklist(
            tasks_root,
            "### ✓ 3. [#3][Scout][Nit] Reword the retry log\n\n**Status**: canceled\n\n"
            "### 4. [#4][Scout][Important] Pin the flaky fixture\n\n**Status**: pending\n",
        )
        out_path = tmp_path / "open-scouts.md"

        completed = _run(tasks_root, out_path, vendor="codex")

        assert completed.returncode == 0, completed.stderr
        assert _section_headings(out_path) == ["## #4 [Scout][Important] Pin the flaky fixture"]

    @pytest.mark.parametrize("vendor", ["codex", "claude"])
    def test_should_distinguish_an_absent_tasklist_when_vendor_is_explicit(
        self, tmp_path, vendor
    ):
        out_path = tmp_path / "open-scouts.md"

        completed = _run(tmp_path / "absent", out_path, vendor=vendor)

        assert completed.returncode == 3
        assert SESSION_ID in completed.stderr
        assert not out_path.exists()

    def test_should_reject_duplicate_ids_without_writing_a_snapshot(self, tmp_path, run_export):
        tasks_root = tmp_path / "codex"
        tasklist = _write_codex_tasklist(
            tasks_root,
            "### 1. [#1][Scout][Nit] First scout\n\n"
            "### 2. [#1][Task] Same ID\n",
        )
        out_path = tmp_path / "open-scouts.md"

        completed = run_export(tasks_root, out_path, vendor="codex")

        assert completed.returncode == 1
        assert str(tasklist) in completed.stderr
        assert 'duplicate task IDs' in completed.stderr
        assert not out_path.exists()
