"""Tests for scripts/learning_store.py, the one write path every
learning-store writer uses.

Each test drives the module in subprocesses against throwaway
folders under tmp_path, so concurrency and a crash between the
temp-file write and the rename are real, not mocked.

Usage:
  ./run-tests.py <this file>
"""

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
RECORD_COUNT = 400

REPLACE_RUN = """
import json, sys
sys.path.insert(0, {scripts_dir!r})
import learning_store
run_name, folder = sys.argv[1], sys.argv[2]
pointers = "".join(json.dumps({{"run": run_name, "line": n}}) + "\\n" for n in range({count}))
counts = json.dumps({{"run": run_name, "escapes": {count}}}) + "\\n"
for _ in range(20):
    learning_store.replace_locked(
        pointers_path=folder + "/pointers.jsonl", pointers_text=pointers,
        counts_path=folder + "/counts.json", counts_text=counts)
"""

CRASHING_REPLACE_RUN = """
import os, sys
sys.path.insert(0, {scripts_dir!r})
import learning_store
learning_store.os.replace = lambda *args: os._exit(9)
folder = sys.argv[1]
learning_store.replace_locked(
    pointers_path=folder + "/pointers.jsonl", pointers_text="new pointer\\n",
    counts_path=folder + "/counts.json", counts_text='{{"escapes": 0}}\\n')
"""


def start_run(script, *args):
    code = script.format(scripts_dir=str(SCRIPTS_DIR), count=RECORD_COUNT)
    return subprocess.Popen([sys.executable, "-c", code, *map(str, args)])


def test_should_make_each_store_file_hold_one_runs_whole_output_never_a_mix_if_two_capture_runs_write_the_store_at_once(tmp_path):
    runs = [start_run(REPLACE_RUN, name, tmp_path) for name in ("run-a", "run-b")]
    assert [run.wait(timeout=120) for run in runs] == [0, 0]

    pointer_lines = (tmp_path / "pointers.jsonl").read_text().splitlines()
    pointer_runs = {json.loads(line)["run"] for line in pointer_lines}
    counts = json.loads((tmp_path / "counts.json").read_text())
    assert len(pointer_lines) == RECORD_COUNT
    assert len(pointer_runs) == 1
    assert pointer_runs == {counts["run"]}


def test_should_keep_its_previous_whole_files_until_a_rerun_replaces_them_if_the_capture_crashes_mid_write(tmp_path):
    (tmp_path / "pointers.jsonl").write_text("old pointer\n")
    (tmp_path / "counts.json").write_text('{"escapes": 2}\n')

    crashed = start_run(CRASHING_REPLACE_RUN, tmp_path)
    assert crashed.wait(timeout=60) == 9
    assert (tmp_path / "pointers.jsonl").read_text() == "old pointer\n"
    assert (tmp_path / "counts.json").read_text() == '{"escapes": 2}\n'

    rerun = start_run(REPLACE_RUN, "run-c", tmp_path)
    assert rerun.wait(timeout=60) == 0
    assert json.loads((tmp_path / "counts.json").read_text())["run"] == "run-c"
