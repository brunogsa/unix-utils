"""Blackbox CLI tests for run-tasklist-merged-write.py.

Each test runs the CLI against a tasklist
file under tmp_path, with the snapshot state folder redirected
there too.

Usage:
  pytest configs/ai-docs/agents-cli/scripts/tests/\
run-tasklist-merged-write.test.py
"""

import importlib
import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "run-tasklist-merged-write.py"
sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

ORIGINAL = "1. [Task] first entry\n2. [Task] second entry\n3. [Task] third entry\n"

SWEPT = "1. [Task] first entry\n2. [Task] third entry\n"


def _run(tmp_path, *args, stdin=""):
    env = {**os.environ, "TASKLIST_WRITE_STATE_DIR": str(tmp_path / "state")}
    return run_python_cli(SCRIPT, *args, stdin=stdin, env=env)


def _run_subprocess(tmp_path, *args, stdin=""):
    env = {**os.environ, "TASKLIST_WRITE_STATE_DIR": str(tmp_path / "state")}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        input=stdin,
        capture_output=True,
        text=True,
        env=env,
    )


def _tasklist(tmp_path, content=ORIGINAL):
    path = tmp_path / "tasklist.md"
    path.write_text(content)
    return path


def test_writes_swept_content_when_file_unchanged_since_snapshot(tmp_path):
    path = _tasklist(tmp_path)

    snapshot = _run_subprocess(tmp_path, "--snapshot", str(path))
    write = _run_subprocess(tmp_path, "--write", str(path), stdin=SWEPT)

    assert snapshot.returncode == 0
    assert snapshot.stdout == ORIGINAL
    assert write.returncode == 0
    assert path.read_text() == SWEPT


def test_keeps_entry_appended_after_snapshot_verbatim_after_swept_content(tmp_path):
    path = _tasklist(tmp_path)
    appended = "4. [Scout] added while the sweeper ran\n"

    _run(tmp_path, "--snapshot", str(path))
    with path.open("a") as handle:
        handle.write(appended)
    write = _run(tmp_path, "--write", str(path), stdin=SWEPT)

    assert write.returncode == 0
    assert path.read_text() == SWEPT + appended


def test_exits_non_zero_naming_file_when_line_inside_snapshot_changed(tmp_path):
    path = _tasklist(tmp_path)

    _run(tmp_path, "--snapshot", str(path))
    path.write_text(ORIGINAL.replace("second", "edited"))
    write = _run_subprocess(tmp_path, "--write", str(path), stdin=SWEPT)

    assert write.returncode != 0
    assert str(path) in write.stderr


def test_exits_non_zero_naming_file_when_file_shrank_since_snapshot(tmp_path):
    path = _tasklist(tmp_path)

    _run(tmp_path, "--snapshot", str(path))
    path.write_text("1. [Task] first entry\n")
    write = _run_subprocess(tmp_path, "--write", str(path), stdin=SWEPT)

    assert write.returncode != 0
    assert str(path) in write.stderr


def test_leaves_file_unchanged_when_file_shrank_since_snapshot(tmp_path):
    path = _tasklist(tmp_path)
    shrunk = "1. [Task] first entry\n"

    _run(tmp_path, "--snapshot", str(path))
    path.write_text(shrunk)
    _run(tmp_path, "--write", str(path), stdin=SWEPT)

    assert path.read_text() == shrunk


def test_exits_non_zero_naming_state_file_when_write_finds_no_snapshot(tmp_path):
    path = _tasklist(tmp_path)

    write = _run_subprocess(tmp_path, "--write", str(path), stdin=SWEPT)

    assert write.returncode != 0
    assert "Traceback" not in write.stderr
    assert str(tmp_path / "state") in write.stderr


def test_leaves_file_unchanged_when_write_finds_no_snapshot(tmp_path):
    path = _tasklist(tmp_path)

    _run(tmp_path, "--write", str(path), stdin=SWEPT)

    assert path.read_text() == ORIGINAL


def test_keeps_default_state_folder_under_harness_generated_folder(tmp_path):
    harness = tmp_path / "harness"
    scripts = harness / "scripts"
    scripts.mkdir(parents=True)
    script_copy = scripts / SCRIPT.name
    script_copy.write_text(SCRIPT.read_text())
    path = _tasklist(tmp_path)
    env = {k: v for k, v in os.environ.items() if k != "TASKLIST_WRITE_STATE_DIR"}

    subprocess.run(
        [sys.executable, str(script_copy), "--snapshot", str(path)],
        capture_output=True,
        text=True,
        env=env,
    )

    state_files = list((harness / ".generated" / "tasklist-merged-write").glob("*.json"))
    assert len(state_files) == 1


def test_leaves_file_unchanged_when_line_inside_snapshot_changed(tmp_path):
    path = _tasklist(tmp_path)
    edited = ORIGINAL.replace("second", "edited")

    _run(tmp_path, "--snapshot", str(path))
    path.write_text(edited)
    _run(tmp_path, "--write", str(path), stdin=SWEPT)

    assert path.read_text() == edited
