"""Tests for scripts/learning_store.py, the one write path every
learning-store writer uses.

Each test drives the module in subprocesses against throwaway
folders under tmp_path, so concurrency and a crash between the
temp-file write and the rename are real, not mocked.

Usage:
  ./run-tests.py <this file>
"""

import hashlib
import importlib
import json
import os
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))
learning_store = importlib.import_module("learning_store")
RECORD_COUNT = 400


@pytest.fixture
def id_secret(tmp_path):
    """Seed a fixed id secret in tmp_path, the folder the
    tests capture into and the capture reads it from."""
    secret_path = tmp_path / learning_store.SECRET_FILE_NAME
    secret_path.write_bytes(b"fixed-test-secret-of-32-bytes-ok!")
    return secret_path

REPLACE_RUN = """
import json, sys
sys.path.insert(0, {scripts_dir!r})
import learning_store
run_name, folder = sys.argv[1], sys.argv[2]
pointers = "".join(json.dumps({{"run": run_name, "line": n}}) + "\\n" for n in range({count}))
counts = json.dumps({{"run": run_name, "escapes": {count}}}) + "\\n"
for _ in range(20):
    with learning_store.locked(folder):
        learning_store.replace_files(
            pointers_path=folder + "/pointers.jsonl", pointers_text=pointers,
            counts_path=folder + "/counts.json", counts_text=counts)
"""

CRASHING_REPLACE_RUN = """
import os, sys
sys.path.insert(0, {scripts_dir!r})
import learning_store
learning_store.os.replace = lambda *args: os._exit(9)
folder = sys.argv[1]
with learning_store.locked(folder):
    learning_store.replace_files(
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


def test_replaces_both_files_while_holding_the_store_lock(tmp_path):
    pointers = tmp_path / "pointers.jsonl"
    counts = tmp_path / "counts.json"
    pointers.write_text("old pointer\n")
    counts.write_text('{"escapes": 2}\n')

    with learning_store.locked(tmp_path):
        learning_store.replace_files(
            pointers_path=pointers,
            pointers_text="new pointer\n",
            counts_path=counts,
            counts_text='{"escapes": 3}\n',
        )

    assert pointers.read_text() == "new pointer\n"
    assert counts.read_text() == '{"escapes": 3}\n'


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


PREVIOUS_COUNTS = '{"a1b2c3d4e5f6": {"escapes": 2}}\n'
PREVIOUS_POINTERS = (
    '{"id": "a1b2c3d4e5f6", "pr_url": "https://github.com/example-org/example-repo/pull/7"}\n'
)
NEW_PR = {
    "pr_url": "https://github.com/example-org/example-repo/pull/8",
    "counts": {"escapes": 1},
}
PR_RECORD_COUNT = 40
UNPARSEABLE_TEXT = "{not json"


def seed_store(folder):
    (folder / "pointers.jsonl").write_text(PREVIOUS_POINTERS)
    (folder / "counts.json").write_text(PREVIOUS_COUNTS)


def break_counts_by_parsing(folder, monkeypatch):
    (folder / "counts.json").write_text(UNPARSEABLE_TEXT)


def break_counts_by_reading(folder, monkeypatch):
    (folder / "counts.json").unlink()
    (folder / "counts.json").mkdir()


def break_pointers_by_parsing(folder, monkeypatch):
    (folder / "pointers.jsonl").write_text(UNPARSEABLE_TEXT + "\n")


def break_counts_by_writing(folder, monkeypatch):
    real_replace = learning_store.os.replace

    def refuse_counts_file(source, destination):
        if Path(destination).name == "counts.json":
            raise PermissionError(13, "Permission denied")
        real_replace(source, destination)

    monkeypatch.setattr(learning_store.os, "replace", refuse_counts_file)


COUNTS_PATH_IS_A_FOLDER = "<counts.json is a folder>"


def stored_counts(counts_path):
    return COUNTS_PATH_IS_A_FOLDER if counts_path.is_dir() else counts_path.read_text()


@pytest.mark.parametrize(
    "broken_file, break_store, expected_counts",
    [
        ("counts.json", break_counts_by_parsing, UNPARSEABLE_TEXT),
        ("counts.json", break_counts_by_reading, COUNTS_PATH_IS_A_FOLDER),
        ("pointers.jsonl", break_pointers_by_parsing, PREVIOUS_COUNTS),
        ("counts.json", break_counts_by_writing, PREVIOUS_COUNTS),
    ],
    ids=["counts unparseable", "counts unreadable", "pointers unparseable", "counts unwritable"],
)
def test_should_fail_naming_its_path_and_change_no_stored_count_if_a_store_file_cant_be_read_parsed_or_written(
    tmp_path, id_secret, monkeypatch, broken_file, break_store, expected_counts
):
    seed_store(tmp_path)
    break_store(tmp_path, monkeypatch)

    with pytest.raises(learning_store.StoreError) as failure:
        learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=[NEW_PR])

    assert str(tmp_path / broken_file) in str(failure.value)
    assert stored_counts(tmp_path / "counts.json") == expected_counts


@pytest.mark.parametrize(
    "counts",
    [
        {"repo": "https://github.com/org/example-repo/pull/101"},
        {"repo": "feat-abc-sync"},
        {"pr_number": 101},
        {"comment": "please rename this variable"},
        {"escapes": "2"},
    ],
    ids=["url value", "branch value", "pr number key", "comment text key", "string count"],
)
def test_should_fail_and_leave_the_counts_file_unchanged_if_the_committed_counts_file_would_hold_a_key_outside_its_fixed_set_or_a_value_that_is_not_a_number_an_iso_8601_utc_time_or_an_opaque_id(
    tmp_path, counts
):
    seed_store(tmp_path)

    with pytest.raises(learning_store.StoreError):
        learning_store.capture(
            counts_path=tmp_path / "counts.json",
            pointers_folder=tmp_path,
            prs=[{"pr_url": NEW_PR["pr_url"], "counts": counts}],
        )

    assert (tmp_path / "counts.json").read_text() == PREVIOUS_COUNTS


def captured_counts_of(tmp_path, counts):
    learning_store.capture(
        counts_path=tmp_path / "counts.json",
        pointers_folder=tmp_path,
        prs=[{"pr_url": NEW_PR["pr_url"], "counts": counts}],
    )
    return list(json.loads((tmp_path / "counts.json").read_text()).values())


def test_should_accept_a_pr_s_classifier_version(tmp_path):
    counts = {"escapes": 1, "classifier_version": 3}

    assert captured_counts_of(tmp_path, counts) == [counts]


def test_should_reject_a_pr_s_classifier_version_that_is_not_a_number(tmp_path):
    with pytest.raises(learning_store.StoreError):
        captured_counts_of(tmp_path, {"escapes": 1, "classifier_version": "v3"})


def test_should_accept_a_pr_s_undecided_comment_count(tmp_path):
    counts = {"escapes": 0, "unclassified": 2}

    assert captured_counts_of(tmp_path, counts) == [counts]


def test_should_reject_a_pr_s_undecided_comment_count_that_is_not_a_number(tmp_path):
    with pytest.raises(learning_store.StoreError):
        captured_counts_of(tmp_path, {"escapes": 0, "unclassified": "two"})


def test_should_accept_a_pr_s_review_rounds(tmp_path):
    counts = {"escapes": 0, "review_rounds": 2}

    assert captured_counts_of(tmp_path, counts) == [counts]


def test_should_accept_a_pr_s_applied_fixes(tmp_path):
    counts = {"escapes": 0, "applied_fixes": 3}

    assert captured_counts_of(tmp_path, counts) == [counts]


def test_should_keep_the_number_of_records_with_no_duplicate_pr_record_when_the_pointers_file_is_deleted_and_capture_runs_again(
    tmp_path,
):
    prs = [
        {
            "pr_url": f"https://github.com/example-org/example-repo/pull/{number}",
            "counts": {"escapes": number % 3, "merged_at": "2026-11-20T14:05:09Z"},
        }
        for number in range(1, PR_RECORD_COUNT + 1)
    ]
    learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=prs)
    counts_before = json.loads((tmp_path / "counts.json").read_text())
    (tmp_path / "pointers.jsonl").unlink()

    learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=prs)

    counts_after = json.loads((tmp_path / "counts.json").read_text())
    assert len(counts_before) == PR_RECORD_COUNT
    assert counts_after == counts_before


CONTENDING_CAPTURE_RUN = """
import sys
from pathlib import Path
sys.path.insert(0, {scripts_dir!r})
import learning_store
pr_url, folder, ready_path = sys.argv[1:4]
if ready_path:
    real_replace = learning_store.replace_whole_file
    def wait_before_replace(path, text):
        learning_store.replace_whole_file = real_replace
        Path(ready_path).touch()
        if sys.stdin.readline() != "release\\n":
            raise RuntimeError("capture was not released")
        real_replace(path, text)
    learning_store.replace_whole_file = wait_before_replace
ran = learning_store.capture(
    counts_path=Path(folder) / "counts.json", pointers_folder=folder, prs=[{{"pr_url": pr_url, "counts": {{"escapes": 1}}}}])
print("ran" if ran else "skipped")
"""
FIRST_PR_URL = "https://github.com/example-org/example-repo/pull/101"
SECOND_PR_URL = "https://github.com/example-org/example-repo/pull/102"
WAIT_FOR_FLAG_SECONDS = 30
CAPTURE_TIMEOUT_SECONDS = 60


@contextmanager
def running_capture(pr_url, folder, ready_path=None):
    code = CONTENDING_CAPTURE_RUN.format(scripts_dir=str(SCRIPTS_DIR))
    process = subprocess.Popen(
        [sys.executable, "-c", code, pr_url, str(folder), str(ready_path) if ready_path else ""],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate()


def wait_for_ready_capture(paths):
    deadline = time.monotonic() + WAIT_FOR_FLAG_SECONDS
    while time.monotonic() < deadline:
        for path in paths:
            if path.exists():
                return path
        time.sleep(0.05)
    raise AssertionError(f"no capture reached its first write: {list(paths)}")


def test_should_make_one_run_the_other_exit_without_doing_anything_and_every_id_in_the_counts_file_resolve_in_the_pointers_file_when_two_captures_start_at_once(
    tmp_path, id_secret
):
    store = tmp_path
    first_ready = tmp_path / "first-capture.ready"
    with running_capture(FIRST_PR_URL, store, first_ready) as first:
        wait_for_ready_capture((first_ready,))
        with running_capture(SECOND_PR_URL, store) as second:
            assert second.communicate(timeout=CAPTURE_TIMEOUT_SECONDS)[0].strip() == "skipped"
        assert first.communicate(input="release\n", timeout=CAPTURE_TIMEOUT_SECONDS)[0].strip() == "ran"

    first_id = learning_store.id_for_pr(FIRST_PR_URL, id_secret.read_bytes())
    counts = json.loads((store / "counts.json").read_text())
    pointers = learning_store.read_pointers(store / "pointers.jsonl")
    assert set(counts) == {first_id}
    assert set(counts) <= set(pointers)


def test_should_make_only_one_run_when_4_captures_start_at_once(tmp_path, id_secret):
    store = tmp_path
    with ExitStack() as captures:
        runs = {}
        for number in range(101, 105):
            pr_url = f"https://github.com/example-org/example-repo/pull/{number}"
            ready_path = tmp_path / f"capture-{number}.ready"
            runs[ready_path] = captures.enter_context(running_capture(pr_url, store, ready_path))
        winner = runs.pop(wait_for_ready_capture(runs))
        outcomes = [run.communicate(timeout=CAPTURE_TIMEOUT_SECONDS)[0].strip() for run in runs.values()]
        outcomes.append(winner.communicate(input="release\n", timeout=CAPTURE_TIMEOUT_SECONDS)[0].strip())

    assert sorted(outcomes) == ["ran", "skipped", "skipped", "skipped"]
    assert len(json.loads((store / "counts.json").read_text())) == 1


def pr_batch(count):
    return [
        {
            "pr_url": f"https://github.com/example-org/example-repo/pull/{number}",
            "counts": {"escapes": number % 3},
        }
        for number in range(1, count + 1)
    ]


CRASH_BEFORE_COUNTS_RUN = """
import os, sys
from pathlib import Path
sys.path.insert(0, {scripts_dir!r})
import learning_store
folder, pr_url = sys.argv[1:3]
real_replace = os.replace
def die_before_counts(source, destination):
    if Path(destination).name == "counts.json":
        os._exit(9)
    real_replace(source, destination)
learning_store.os.replace = die_before_counts
learning_store.capture(
    counts_path=Path(folder) / "counts.json", pointers_folder=folder,
    prs=[{{"pr_url": pr_url, "counts": {{"escapes": 1}}}}])
"""
CRASH_PR_URL = "https://github.com/example-org/example-repo/pull/41"


def crash_capture_before_counts_replace(folder):
    code = CRASH_BEFORE_COUNTS_RUN.format(scripts_dir=str(SCRIPTS_DIR))
    crashed = subprocess.run(
        [sys.executable, "-c", code, str(folder), CRASH_PR_URL], timeout=60
    )
    assert crashed.returncode == 9


def test_should_make_every_counted_id_still_resolve_in_the_pointers_file_if_the_capture_crashes_between_replacing_the_pointers_file_and_replacing_the_counts_file(
    tmp_path, id_secret
):
    learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=pr_batch(PR_RECORD_COUNT))

    crash_capture_before_counts_replace(tmp_path)

    counts = json.loads((tmp_path / "counts.json").read_text())
    pointers = learning_store.read_pointers(tmp_path / "pointers.jsonl")
    assert len(counts) == PR_RECORD_COUNT
    assert set(counts) <= set(pointers)
    assert len(set(pointers) - set(counts)) == 1

    learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=pr_batch(PR_RECORD_COUNT + 1))

    counts = json.loads((tmp_path / "counts.json").read_text())
    pointer_lines = (tmp_path / "pointers.jsonl").read_text().splitlines()
    pointer_ids = [json.loads(line)["id"] for line in pointer_lines]
    assert len(counts) == PR_RECORD_COUNT + 1
    assert sorted(pointer_ids) == sorted(counts)


def test_should_re_capture_it_and_never_list_it_as_lost_if_a_crash_leaves_a_pointer_with_no_counts_record_for_a_pr_that_can_still_be_re_captured(
    tmp_path, id_secret
):
    secret = id_secret.read_bytes()
    orphans = [
        {"pr_url": FIRST_PR_URL, "counts": {"escapes": 1, "merged_at": "2026-11-20T14:05:09Z"}},
        {"pr_url": SECOND_PR_URL, "counts": {"escapes": 0}},
    ]
    pointer_entries = [
        {"id": learning_store.id_for_pr(orphans[0]["pr_url"], secret),
         "pr_url": orphans[0]["pr_url"], "had_transcript": True},
        {"id": learning_store.id_for_pr(orphans[1]["pr_url"], secret),
         "pr_url": orphans[1]["pr_url"], "had_transcript": False},
    ]
    (tmp_path / "pointers.jsonl").write_text(
        "".join(json.dumps(entry) + "\n" for entry in pointer_entries)
    )

    learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=orphans)

    counts = json.loads((tmp_path / "counts.json").read_text())
    pointers = learning_store.read_pointers(tmp_path / "pointers.jsonl")
    assert set(counts) == {entry["id"] for entry in pointer_entries}
    assert all("lost" not in record for record in counts.values())
    assert pointers == {entry["id"]: entry for entry in pointer_entries}


def test_should_fail_loudly_and_start_no_new_id_space_if_the_material_that_derives_ids_is_missing_while_records_already_exist(
    tmp_path, id_secret
):
    learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=pr_batch(PR_RECORD_COUNT))
    counts_before = (tmp_path / "counts.json").read_text()
    id_secret.unlink()

    with pytest.raises(learning_store.StoreError) as failure:
        learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=[NEW_PR])

    assert str(id_secret) in str(failure.value)
    assert (tmp_path / "counts.json").read_text() == counts_before
    assert len(json.loads(counts_before)) == PR_RECORD_COUNT
    assert not id_secret.exists()


@pytest.mark.parametrize(
    "short_secret", [b"", b"short"], ids=["empty secret file", "five byte secret file"]
)
def test_should_fail_naming_the_secret_file_and_never_use_it_as_the_key_if_it_holds_fewer_bytes_than_a_whole_secret(
    tmp_path, id_secret, short_secret
):
    id_secret.write_bytes(short_secret)

    with pytest.raises(learning_store.StoreError) as failure:
        learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=[NEW_PR])

    assert str(id_secret) in str(failure.value)
    assert not (tmp_path / "counts.json").exists()
    assert id_secret.read_bytes() == short_secret


def test_should_leave_no_secret_file_behind_if_the_capture_stops_before_the_new_secret_is_complete(
    tmp_path, id_secret, monkeypatch
):
    id_secret.unlink()

    def stop_before_publishing(source, destination):
        raise KeyboardInterrupt

    monkeypatch.setattr(learning_store.os, "link", stop_before_publishing)

    with pytest.raises(KeyboardInterrupt):
        learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=[NEW_PR])

    assert not id_secret.exists()


PUBLIC_REPO_NAMES = ("example-repo", "example-api", "example-web")
PUBLIC_PR_NUMBER_LIMIT = 3000


def public_id_guesses():
    """Every id someone computes from the public code alone: an
    unkeyed SHA-256 prefix of a repo and PR number spelled the
    ways the code or a URL spells them."""
    for repo in PUBLIC_REPO_NAMES:
        for number in range(1, PUBLIC_PR_NUMBER_LIMIT + 1):
            spellings = (
                f"https://github.com/example-org/{repo}/pull/{number}",
                f"example-org/{repo}#{number}",
                f"{repo}#{number}",
                f"{repo}/{number}",
                f"{repo}{number}",
            )
            for spelling in spellings:
                yield hashlib.sha256(spelling.encode("utf-8")).hexdigest()[:12]


def test_should_write_opaque_ids_that_cannot_be_enumerated_back_to_a_repo_or_a_pr_number(
    tmp_path,
):
    prs = [
        {
            "pr_url": f"https://github.com/example-org/example-repo/pull/{number}",
            "counts": {"escapes": number % 3},
        }
        for number in (7, 101, 1450, 2999)
    ]

    learning_store.capture(counts_path=tmp_path / "counts.json", pointers_folder=tmp_path, prs=prs)

    stored_ids = set(json.loads((tmp_path / "counts.json").read_text()))
    assert len(stored_ids) == len(prs)
    assert stored_ids.isdisjoint(set(public_id_guesses()))


APPEND_RUN = """
import sys
from datetime import datetime
sys.path.insert(0, {scripts_dir!r})
import learning_store
run_name, folder, when = sys.argv[1:4]
for number in range({count}):
    learning_store.append_record(
        folder, {{"run": run_name, "number": number, "text": "x" * 6000}},
        now=datetime.fromisoformat(when))
"""


def utc(timestamp):
    return datetime.fromisoformat(timestamp + "+00:00")


def survivors_after_pruning(folder, day_names, now):
    """Create one day file per name, last written at the end of
    its UTC day, prune as of now, and list the names left."""
    folder.mkdir()
    for day in day_names:
        day_file = folder / f"{day}.jsonl"
        day_file.write_text("{}\n")
        last_write = utc(f"{day}T23:59:59").timestamp()
        os.utime(day_file, (last_write, last_write))
    learning_store.prune_day_files(folder, now=utc(now))
    return sorted(path.stem for path in folder.iterdir())


def test_should_write_a_record_to_the_file_of_its_utc_capture_day(tmp_path):
    learning_store.append_record(
        tmp_path, {"run": "capture", "number": 0}, now=utc("2026-11-20T23:59:59")
    )
    learning_store.append_record(
        tmp_path, {"run": "capture", "number": 1}, now=utc("2026-11-21T00:00:01")
    )

    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "2026-11-20.jsonl",
        "2026-11-21.jsonl",
    ]
    first_day = (tmp_path / "2026-11-20.jsonl").read_text().splitlines()
    second_day = (tmp_path / "2026-11-21.jsonl").read_text().splitlines()
    assert [json.loads(line)["number"] for line in first_day] == [0]
    assert [json.loads(line)["number"] for line in second_day] == [1]


def test_should_keep_every_record_whole_under_concurrent_appends(tmp_path):
    runs = [
        start_run(APPEND_RUN, name, tmp_path, "2026-11-21T00:00:01+00:00")
        for name in ("capture", "address-skill")
    ]
    assert [run.wait(timeout=120) for run in runs] == [0, 0]

    day_lines = (tmp_path / "2026-11-21.jsonl").read_text().splitlines()
    day_records = [json.loads(line) for line in day_lines]
    assert len(day_records) == 2 * RECORD_COUNT
    assert all(record["text"] == "x" * 6000 for record in day_records)


def test_should_delete_a_day_file_older_than_45_days(tmp_path):
    assert survivors_after_pruning(
        tmp_path / "november", ["2026-10-01", "2026-10-06", "2026-10-07", "2026-10-10"],
        "2026-11-21T00:00:00",
    ) == ["2026-10-07", "2026-10-10"]
    assert survivors_after_pruning(
        tmp_path / "january", ["2026-11-30", "2026-12-01"], "2027-01-15T00:00:00"
    ) == ["2026-12-01"]


ESCAPE_PR_URL = "https://github.com/example-org/example-repo/pull/55"
ESCAPE_LEARNING = {
    "proof_key": ["gh:example-org/example-repo:2001", 1],
    "comment": "The retry loop never stops when the queue is empty.",
}
ESCAPE_PR = {
    "pr_url": ESCAPE_PR_URL,
    "counts": {"escapes": 1},
    "learnings": [ESCAPE_LEARNING],
}
CAPTURE_TIME = "2026-11-21T10:00:00+00:00"

CRASH_AFTER_APPEND_RUN = """
import json, os, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, {scripts_dir!r})
import learning_store
folder, store, pr = sys.argv[1:4]
real_replace = os.replace
def die_before_counts(source, destination):
    if Path(destination).name == "counts.json":
        os._exit(9)
    real_replace(source, destination)
learning_store.os.replace = die_before_counts
learning_store.capture(
    counts_path=Path(folder) / "counts.json", pointers_folder=folder,
    learning_folder=store, prs=[json.loads(pr)],
    now=datetime.fromisoformat({when!r}))
"""


def crash_after_appending_the_learning_record(folder, store):
    code = CRASH_AFTER_APPEND_RUN.format(
        scripts_dir=str(SCRIPTS_DIR), when=CAPTURE_TIME
    )
    crashed = subprocess.run(
        [sys.executable, "-c", code, str(folder), str(store), json.dumps(ESCAPE_PR)],
        timeout=60,
    )
    assert crashed.returncode == 9


def crash_mid_append_leaving_a_partial_line(folder, store):
    store.mkdir()
    (store / "2026-11-21.jsonl").write_text('{"proof_key": ["gh:example-org/exa')


def capture_the_escape_again(tmp_path, store):
    """Re-run the capture a crash interrupted; return the counts
    it wrote and the lines of the learning day file."""
    learning_store.capture(
        counts_path=tmp_path / "counts.json",
        pointers_folder=tmp_path,
        learning_folder=store,
        prs=[ESCAPE_PR],
        now=utc("2026-11-21T10:05:00"),
    )
    counts = json.loads((tmp_path / "counts.json").read_text())
    return counts, (store / "2026-11-21.jsonl").read_text().splitlines()


def test_should_count_the_escape_once_and_keep_both_records_if_a_capture_crashes_after_appending(
    tmp_path, id_secret
):
    store = tmp_path / "learning"
    crash_after_appending_the_learning_record(tmp_path, store)

    counts, day_lines = capture_the_escape_again(tmp_path, store)

    assert list(counts.values()) == [{"escapes": 1}]
    assert [json.loads(line) for line in day_lines] == [
        {**ESCAPE_LEARNING, "captured_at": "2026-11-21T10:00:00Z"},
        {**ESCAPE_LEARNING, "captured_at": "2026-11-21T10:05:00Z"},
    ]


def test_should_count_the_escape_once_and_leave_the_partial_line_unreadable_if_a_capture_crashes_mid_append(
    tmp_path, id_secret
):
    store = tmp_path / "learning"
    crash_mid_append_leaving_a_partial_line(tmp_path, store)

    counts, day_lines = capture_the_escape_again(tmp_path, store)

    day_file = store / "2026-11-21.jsonl"
    assert list(counts.values()) == [{"escapes": 1}]
    assert json.loads(day_lines[-1]) == {
        **ESCAPE_LEARNING, "captured_at": "2026-11-21T10:05:00Z"}
    assert len(day_lines) == 2
    with pytest.raises(learning_store.StoreError) as failure:
        learning_store.read_learning_records(day_file)
    assert f"{day_file}: line 1" in str(failure.value)


def test_should_still_write_the_escape_s_count_warn_naming_its_opaque_id_and_append_nothing_on_a_second_capture_when_the_learning_store_append_fails(
    tmp_path, id_secret, recwarn
):
    blocked_store = tmp_path / "learning-is-a-file"
    blocked_store.write_text("not a folder")

    learning_store.capture(
        counts_path=tmp_path / "counts.json",
        pointers_folder=tmp_path,
        learning_folder=blocked_store,
        prs=[ESCAPE_PR],
        now=utc("2026-11-21T10:00:00"),
    )

    escape_id = learning_store.id_for_pr(
        ESCAPE_PR_URL, learning_store.read_secret(id_secret)
    )
    assert list(json.loads((tmp_path / "counts.json").read_text()).values()) == [
        {"escapes": 1}
    ]
    assert [escape_id in str(warning.message) for warning in recwarn.list] == [True]
    assert ESCAPE_PR_URL not in str(recwarn.list[0].message)

    working_store = tmp_path / "learning"
    learning_store.capture(
        counts_path=tmp_path / "counts.json",
        pointers_folder=tmp_path,
        learning_folder=working_store,
        prs=[ESCAPE_PR],
        now=utc("2026-11-21T10:05:00"),
    )

    assert not working_store.exists()
    assert len(recwarn.list) == 1


def test_should_write_the_counts_file_at_its_given_committed_path_and_the_pointers_file_in_its_given_gitignored_folder_when_a_capture_runs_with_the_two_locations_apart(
    tmp_path,
):
    committed = tmp_path / "usage-history"
    gitignored = tmp_path / "review-pointers"
    committed.mkdir()
    gitignored.mkdir()
    counts_path = committed / "review-counts.json"

    ran = learning_store.capture(
        counts_path=counts_path, pointers_folder=gitignored, prs=[NEW_PR]
    )

    assert ran is True
    assert sorted(path.name for path in committed.iterdir()) == ["review-counts.json"]
    assert sorted(path.name for path in gitignored.iterdir()) == [
        ".store.lock",
        "hmac-secret",
        "pointers.jsonl",
    ]
    assert NEW_PR["pr_url"] in (gitignored / "pointers.jsonl").read_text()
    assert NEW_PR["pr_url"] not in counts_path.read_text()


def test_should_keep_the_id_secret_in_the_pointers_folder_the_capture_writes_into_never_at_another_path(
    tmp_path,
):
    pointers_folder = tmp_path / "review-pointers"
    pointers_folder.mkdir()

    learning_store.capture(
        counts_path=tmp_path / "counts.json", pointers_folder=pointers_folder, prs=[NEW_PR]
    )

    secret_path = pointers_folder / "hmac-secret"
    assert secret_path.is_file()
    assert len(secret_path.read_bytes()) == learning_store.SECRET_BYTES


def test_should_name_the_pr_of_an_outcome_record_in_the_failure_mark_when_the_record_carries_it_under_pr(
    tmp_path,
):
    outcome_record = {
        "finding_id": "finding-7",
        "outcome": "APPLIED",
        "pr": "https://github.com/acme/orders/pull/412",
    }

    learning_store.record_write_failure(tmp_path, outcome_record, "disk full")

    ((_, mark),) = learning_store.read_write_failures(tmp_path)
    assert mark["pr_url"] == "https://github.com/acme/orders/pull/412"


def test_should_leave_one_unresolved_mark_naming_the_finding_the_pr_and_the_reason_when_a_record_write_failed(
    tmp_path,
):
    failed_record = {
        "finding_id": "finding-9",
        "pr_url": "https://github.com/acme/orders/pull/731",
    }
    failed_at = datetime(2026, 11, 20, 8, 30, 15, tzinfo=timezone.utc)

    learning_store.record_write_failure(
        tmp_path, failed_record, "cannot write: disk full", now=failed_at
    )

    ((_, mark),) = learning_store.read_write_failures(tmp_path)
    assert mark == {
        "failed_at": "2026-11-20T08:30:15Z",
        "finding_id": "finding-9",
        "pr_url": "https://github.com/acme/orders/pull/731",
        "reason": "cannot write: disk full",
        "resolved": None,
    }


def test_should_raise_a_store_error_naming_the_mark_folder_when_the_write_failures_folder_is_a_plain_file(
    tmp_path,
):
    blocker = tmp_path / learning_store.WRITE_FAILURES_FOLDER_NAME
    blocker.write_text("not a folder\n")

    with pytest.raises(learning_store.StoreError) as raised:
        learning_store.record_write_failure(
            tmp_path, {"finding_id": "finding-9"}, "disk full"
        )

    assert str(blocker) in str(raised.value)


def test_should_raise_a_value_error_and_leave_the_mark_unresolved_when_the_resolution_is_not_one_of_the_two_legal_values(
    tmp_path,
):
    learning_store.record_write_failure(
        tmp_path, {"finding_id": "finding-9"}, "disk full"
    )
    ((mark_path, _),) = learning_store.read_write_failures(tmp_path)
    bytes_before = mark_path.read_bytes()

    with pytest.raises(ValueError, match="acknowleged"):
        learning_store.resolve_write_failures(tmp_path, "acknowleged")

    assert mark_path.read_bytes() == bytes_before
    assert len(learning_store.unresolved_write_failures(tmp_path)) == 1


def test_should_create_the_missing_folders_and_write_the_file_when_its_folder_does_not_exist_yet(
    tmp_path,
):
    path = tmp_path / "run-values" / "nested" / "unlinked-runs.json"

    learning_store.replace_whole_file(path, '{"runs": []}\n')

    assert path.read_text(encoding="utf-8") == '{"runs": []}\n'


def test_should_raise_a_store_error_naming_the_file_when_its_folder_path_is_a_plain_file(
    tmp_path,
):
    blocker = tmp_path / "run-values"
    blocker.write_text("not a folder\n")
    path = blocker / "unlinked-runs.json"

    with pytest.raises(learning_store.StoreError) as raised:
        learning_store.replace_whole_file(path, '{"runs": []}\n')

    assert str(path) in str(raised.value)


