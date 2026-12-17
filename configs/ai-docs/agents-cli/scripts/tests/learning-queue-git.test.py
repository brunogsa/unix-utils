import runpy
import subprocess
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SCRIPTS_DIR.parents[3]
APPEND_SCRIPT = SCRIPTS_DIR / "append-learning-record.py"


def test_git_tracks_no_default_learning_queue_records_and_ignores_new_day_files(monkeypatch):
    with monkeypatch.context() as context:
        context.syspath_prepend(str(SCRIPTS_DIR))
        append = runpy.run_path(str(APPEND_SCRIPT))
    queue = append["DEFAULT_LEARNING_FOLDER"].relative_to(REPO_ROOT)

    tracked = subprocess.run(
        ["git", "ls-files", "--", str(queue)], cwd=REPO_ROOT,
        capture_output=True, text=True, check=True,
    )
    day_file = queue / "2026-12-01.jsonl"
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "--", str(day_file)], cwd=REPO_ROOT,
        capture_output=True, text=True,
    )

    assert tracked.stdout == ""
    assert ignored.returncode == 0, f"{day_file}: {ignored.stderr}"
