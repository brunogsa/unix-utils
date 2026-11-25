"""Tests for scripts/append-learning-record.py, the script the
address skills call to append one outcome record to the learning
queue.

Each test runs the script in a subprocess against a throwaway
learning folder and, where git matters, a throwaway git repo
under tmp_path, so nothing touches the real learning store.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import fcntl
import importlib.util
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

learning_store = importlib.import_module("learning_store")

SCRIPT = SCRIPTS_DIR / "append-learning-record.py"
CAPTURE_SCRIPT = (SCRIPTS_DIR.parent / "skills" / "usage-audit" / "scripts"
                  / "capture-review-measures.py")
VERDICT_STAMP = "b7c8d9e"

# Long enough for a script that ignores the lock to have
# written, since a run's start-up alone takes about 0.1 second.
LOCK_WAIT_SECONDS = 1.5


def load_script_module(path, name):
    """Import a script whose hyphenated file name import_module
    cannot reach."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(repo, *args):
    """Run git in repo with a fixed author and no signing."""
    result = subprocess.run(
        ["git", "-c", "user.name=Test Author",
         "-c", "user.email=author@example.com",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, capture_output=True, text=True, check=True)
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """A git repo on branch fix-retry with one commit."""
    repo_dir = tmp_path / "work-repo"
    repo_dir.mkdir()
    git(repo_dir, "init", "-q", "-b", "fix-retry")
    (repo_dir / "retry.py").write_text("attempts = 3\n")
    git(repo_dir, "add", "retry.py")
    git(repo_dir, "commit", "-q", "-m", "add retry")
    return repo_dir


def run_script(cwd, learning_folder, record, *extra_args, env_overrides=None):
    """Run the script with record on stdin. The git ceiling
    stops a non-repo cwd from finding a repo further up."""
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(Path(cwd).parent),
           **(env_overrides or {})}
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--learning-folder",
         str(learning_folder), *extra_args],
        input=json.dumps(record), cwd=cwd, env=env,
        capture_output=True, text=True)


def read_queue(learning_folder):
    """Every record in every day file of the folder."""
    return [json.loads(line)
            for day_file in sorted(Path(learning_folder).glob("*.jsonl"))
            for line in day_file.read_text().splitlines()]


def applied_record(finding_id):
    return {"finding_id": finding_id, "outcome": "APPLIED",
            "sha": "0a1b2c3", "written_by": "address-verdicts"}


def test_should_make_the_record_carry_the_findings_commit_stamp_and_a_pointer_to_the_code_frozen_at_the_outcome_when_an_address_skill_records_an_outcome(
        repo, tmp_path):
    learning_folder = tmp_path / "learning"
    head_sha = git(repo, "rev-parse", "HEAD")

    verdict = run_script(repo, learning_folder, applied_record("finding-verdict"),
                         "--stamp", VERDICT_STAMP)
    pr_comment = run_script(repo, learning_folder, applied_record("finding-comment"))

    assert (verdict.returncode, pr_comment.returncode) == (0, 0), (
        verdict.stderr + pr_comment.stderr)
    by_id = {record["finding_id"]: record for record in read_queue(learning_folder)}
    assert by_id["finding-verdict"]["commit_stamp"] == VERDICT_STAMP
    assert by_id["finding-verdict"]["frozen_code"] == head_sha
    assert by_id["finding-comment"]["commit_stamp"] is None
    assert by_id["finding-comment"]["frozen_code"] == head_sha


@pytest.mark.parametrize("owned_key", [
    "commit_stamp", "frozen_code", "repo", "branch", "cwd"])
def test_should_exit_2_naming_the_key_and_write_nothing_when_the_record_on_stdin_already_holds_a_key_the_script_owns(
        repo, tmp_path, owned_key):
    learning_folder = tmp_path / "learning"
    record = {**applied_record("finding-owned"), owned_key: "caller-value"}

    result = run_script(repo, learning_folder, record)

    assert result.returncode == 2
    assert owned_key in result.stderr
    assert not learning_folder.exists()


def test_should_make_each_record_mark_the_stamp_repo_and_branch_absent_and_carry_the_cwd_path_and_the_run_not_fail_on_it_when_quality_gate_runs_with_no_git_repo(
        tmp_path):
    no_repo = tmp_path / "plain-folder"
    no_repo.mkdir()
    learning_folder = tmp_path / "learning"

    result = run_script(no_repo, learning_folder, applied_record("finding-gate"))

    assert result.returncode == 0, result.stderr
    [record] = read_queue(learning_folder)
    assert record["commit_stamp"] is None
    assert record["repo"] is None
    assert record["branch"] is None
    assert record["cwd"] == str(no_repo.resolve())


def test_should_make_the_append_script_and_the_review_capture_write_to_the_same_default_queue_folder_when_neither_is_given_a_folder():
    append_script = load_script_module(SCRIPT, "append_learning_record")
    capture = load_script_module(CAPTURE_SCRIPT, "capture_review_measures")

    assert append_script.DEFAULT_LEARNING_FOLDER == Path(
        capture.default_stores().learning_folder)


def test_should_keep_the_default_learning_queue_out_of_git_so_a_day_file_the_script_writes_there_is_never_listed_by_git_status():
    script = load_script_module(SCRIPT, "append_learning_record")
    day_file = script.DEFAULT_LEARNING_FOLDER / "2026-11-25.jsonl"

    check = subprocess.run(
        ["git", "check-ignore", "-q", str(day_file)],
        cwd=SCRIPTS_DIR, capture_output=True, text=True)

    assert check.returncode == 0, (
        f"{day_file} is not git-ignored: {check.stderr}")


def test_should_make_the_queue_hold_every_record_from_both_each_one_whole_when_two_address_runs_on_different_prs_append_to_the_learning_queue_at_the_same_time(
        repo, tmp_path):
    learning_folder = tmp_path / "learning"
    finding_ids_by_pr = {
        "first-pr": ["first-pr-a", "first-pr-b", "first-pr-c"],
        "second-pr": ["second-pr-a", "second-pr-b", "second-pr-c"],
    }

    def address_run(finding_ids):
        return [run_script(repo, learning_folder, applied_record(finding_id))
                for finding_id in finding_ids]

    with ThreadPoolExecutor(max_workers=2) as pool:
        runs = list(pool.map(address_run, finding_ids_by_pr.values()))

    assert [r.returncode for run in runs for r in run] == [0] * 6
    lines = [line for day_file in learning_folder.glob("*.jsonl")
             for line in day_file.read_text().splitlines()]
    assert sorted(json.loads(line)["finding_id"] for line in lines) == sorted(
        finding_id for ids in finding_ids_by_pr.values() for finding_id in ids)


def test_should_make_the_script_wait_for_the_lock_on_the_day_file_and_append_its_record_only_after_it_is_released_when_another_writer_holds_the_lock(
        repo, tmp_path):
    learning_folder = tmp_path / "learning"
    learning_folder.mkdir()
    day_file = learning_folder / f"{datetime.now(timezone.utc):%Y-%m-%d}.jsonl"
    day_file.touch()
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(repo.parent)}

    with open(day_file, "ab") as other_writer:
        fcntl.flock(other_writer, fcntl.LOCK_EX)
        script = subprocess.Popen(
            [sys.executable, str(SCRIPT), "--learning-folder",
             str(learning_folder)],
            stdin=subprocess.PIPE, cwd=repo, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        script.stdin.write(json.dumps(applied_record("finding-locked")))
        script.stdin.close()
        time.sleep(LOCK_WAIT_SECONDS)
        waited_for_lock = script.poll() is None
        record_written_early = day_file.read_text() != ""

    script.communicate(timeout=30)
    assert waited_for_lock and not record_written_early
    assert script.returncode == 0
    assert [record["finding_id"] for record in read_queue(learning_folder)] == [
        "finding-locked"]


def test_should_make_the_learning_queue_still_hold_every_record_that_file_produced_while_its_day_file_is_45_days_old_or_less_if_the_verdict_file_is_deleted_before_the_learning_step_runs(
        repo, tmp_path):
    learning_folder = tmp_path / "learning"
    verdict_file = tmp_path / "verdict_quality-gate_fix-retry.md"
    verdict_file.write_text("three findings were applied\n")
    finding_ids = ["finding-retry-cap", "finding-backoff", "finding-timeout"]
    runs = [run_script(repo, learning_folder, applied_record(finding_id),
                       "--stamp", VERDICT_STAMP)
            for finding_id in finding_ids]

    verdict_file.unlink()

    assert [run.returncode for run in runs] == [0, 0, 0]
    assert [record["finding_id"] for record in read_queue(learning_folder)] == finding_ids
    assert {record["commit_stamp"] for record in read_queue(learning_folder)} == {VERDICT_STAMP}


def test_should_warn_the_developer_listing_that_finding_keep_the_run_unfailed_still_apply_and_reply_and_leave_an_address_ai_comments_code_file_marker_unstripped_if_writing_a_findings_record_to_the_learning_queue_fails(
        repo, tmp_path):
    unwritable_folder = tmp_path / "learning-is-a-file"
    unwritable_folder.write_text("not a directory\n")

    failed = run_script(repo, unwritable_folder, applied_record("finding-marker-one"))
    bad_input = subprocess.run(
        [sys.executable, str(SCRIPT), "--learning-folder", str(unwritable_folder)],
        input="not json", cwd=repo, capture_output=True, text=True)

    assert failed.returncode == 1
    assert "finding-marker-one" in failed.stderr
    assert bad_input.returncode == 2
    assert "finding-marker-one" not in bad_input.stderr


def test_should_exit_2_and_write_nothing_when_stdin_holds_bytes_that_are_not_valid_utf8(
        repo, tmp_path):
    learning_folder = tmp_path / "learning"

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--learning-folder", str(learning_folder)],
        input=b"\xff", cwd=repo, capture_output=True)

    assert result.returncode == 2
    assert b"stdin is not one JSON record" in result.stderr
    assert not learning_folder.exists()


def test_should_exit_2_and_write_nothing_when_stdin_holds_a_json_array_instead_of_an_object(
        repo, tmp_path):
    learning_folder = tmp_path / "learning"

    result = run_script(repo, learning_folder, [])

    assert result.returncode == 2
    assert "stdin must hold one JSON object" in result.stderr
    assert not learning_folder.exists()


def test_should_record_frozen_code_as_absent_and_still_exit_0_when_git_is_not_installed(
        repo, tmp_path):
    learning_folder = tmp_path / "learning"
    no_git_folder = tmp_path / "bin-without-git"
    no_git_folder.mkdir()

    result = run_script(repo, learning_folder, applied_record("finding-no-git"),
                        env_overrides={"PATH": str(no_git_folder)})

    assert result.returncode == 0, result.stderr
    [record] = read_queue(learning_folder)
    assert record["frozen_code"] is None


def test_should_make_the_findings_record_still_be_readable_in_the_learning_queue_while_its_day_file_is_45_days_old_or_less_when_a_findings_pr_merges_after_its_marker_was_stripped(
        repo, tmp_path):
    learning_folder = tmp_path / "learning"
    recorded_at = datetime(2026, 11, 22, 14, 3, tzinfo=timezone.utc)
    record = {**applied_record("finding-marker"), "sha": "4f9e2c1"}
    result = run_script(repo, learning_folder, record)
    assert result.returncode == 0, result.stderr
    [written_file] = learning_folder.glob("*.jsonl")
    day_file = learning_folder / "2026-11-22.jsonl"
    written_file.rename(day_file)
    os.utime(day_file, (recorded_at.timestamp(), recorded_at.timestamp()))
    (repo / "retry.py").write_text("attempts = 3\n")

    learning_store.prune_day_files(
        learning_folder, now=datetime(2026, 12, 3, tzinfo=timezone.utc))

    [kept] = learning_store.read_learning_records(day_file)
    assert (kept["finding_id"], kept["outcome"], kept["sha"]) == (
        "finding-marker", "APPLIED", "4f9e2c1")
