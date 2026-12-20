"""Tests for the batch window the batch run of
/improve-from-user reads before it proposes anything.

Every store is a fixture under pytest's tmp_path, filled
through learning_store.append_record with the record shape the
capture writes for an escaped comment.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SKILL_SCRIPTS = Path(__file__).resolve().parent.parent
CHECKOUT_SKILL_SCRIPTS = SKILL_SCRIPTS.parent if SKILL_SCRIPTS.name == "mutants" else SKILL_SCRIPTS
CLAUDE_DIR = CHECKOUT_SKILL_SCRIPTS.parents[2]
SHARED_SCRIPTS = CLAUDE_DIR / "scripts"
sys.path.insert(0, str(SHARED_SCRIPTS))
sys.path.insert(0, str(SKILL_SCRIPTS))
learning_store = importlib.import_module("learning_store")
learning_window = importlib.import_module("learning_window")

NOW = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
PR_URL = "https://github.com/acme/orders/pull/412"


def test_imports_shared_helpers_from_the_checkout_when_the_script_is_mirrored(tmp_path):
    checkout = tmp_path / "agents-cli"
    mirror = checkout / "skills/improve-from-user/scripts/mutants"
    mirror.mkdir(parents=True)
    for directory in ("scripts", "lib"):
        (checkout / directory).symlink_to(CLAUDE_DIR / directory)
    for name in ("learning_window.py", "learning_dedupe.py"):
        shutil.copy2(SKILL_SCRIPTS / name, mirror / name)

    result = subprocess.run(
        [sys.executable, "-c", "import learning_window; print(learning_window.CLAIM_HOURS)"],
        cwd=mirror, capture_output=True, text=True,
    )

    assert (result.returncode, result.stdout, result.stderr) == (0, "24\n", "")


def append(folder, number, captured, **extra):
    record = {
        "proof_key": [f"gh:acme/orders:{number}", 1],
        "comment": f"comment {number}", "pr_url": PR_URL,
        "merged_sha": "9f2c1ab7",
        "captured_at": f"{captured:%Y-%m-%dT%H:%M:%SZ}", **extra}
    learning_store.append_record(folder, record, now=captured)


def test_should_report_their_count_and_leave_them_queued_when_improve_from_user_last_3_weeks_runs_over_a_store_holding_learnings_from_5_weeks_ago(
        tmp_path):
    for number in range(4):
        append(tmp_path, number, NOW - timedelta(weeks=5))
    for number in range(4, 10):
        append(tmp_path, number, NOW - timedelta(weeks=1))

    window = learning_window.read_window(tmp_path, weeks=3, now=NOW)

    assert len(window["outside_window"]) == 4
    assert all(not each["outcome"] for each in window["outside_window"])
    assert len(window["queued"]) == 6


def test_should_list_none_of_them_as_queued_when_a_batch_run_covers_learnings_that_already_carry_outcomes(
        tmp_path):
    for number in range(5):
        append(tmp_path, number, NOW - timedelta(days=2),
               learning_outcome="APPLIED")

    window = learning_window.read_window(tmp_path, pr=PR_URL, now=NOW)

    assert window["queued"] == []


def test_should_list_a_learning_as_queued_when_it_carries_only_the_address_skills_outcome_and_no_batch_decision(
        tmp_path):
    for number, outcome in enumerate(("APPLIED", "INVALID", "SKIPPED")):
        append(tmp_path, number, NOW - timedelta(days=2),
               outcome=outcome)
    append(tmp_path, 9, NOW - timedelta(days=2),
           outcome="APPLIED", learning_outcome="change landed")

    window = learning_window.read_window(tmp_path, pr=PR_URL, now=NOW)

    assert sorted(each["proof_key"][0] for each in window["queued"]) == [
        "gh:acme/orders:0", "gh:acme/orders:1", "gh:acme/orders:2"]


def test_should_report_0_queued_learnings_and_pass_completeness_when_a_batch_run_reads_an_intact_empty_store(
        tmp_path):
    window = learning_window.read_window(tmp_path, now=NOW)

    assert window["queued"] == []
    assert window["complete"] is True


def test_should_count_a_learning_inside_the_window_when_its_capture_timestamp_sits_exactly_on_the_window_start(
        tmp_path):
    append(tmp_path, 1, NOW - timedelta(weeks=3))
    append(tmp_path, 2, NOW - timedelta(weeks=3, seconds=1))

    window = learning_window.read_window(tmp_path, weeks=3, now=NOW)

    window_start = NOW - timedelta(weeks=3)
    assert [each["captured_at"] for each in window["queued"]] == [
        f"{window_start:%Y-%m-%dT%H:%M:%SZ}"]
    assert len(window["outside_window"]) == 1


def test_should_report_completeness_failed_never_nothing_to_learn_when_the_store_is_missing(
        tmp_path):
    window = learning_window.read_window(tmp_path / "never-created", now=NOW)

    assert window["complete"] is False
    assert window["queued"] == []
    assert "missing" in window["failure"]


def test_should_fail_completeness_name_each_record_and_still_process_every_readable_learning_when_a_record_is_unreadable_cut_off_or_missing_a_field(
        tmp_path):
    stamp = f"{NOW - timedelta(days=1):%Y-%m-%dT%H:%M:%SZ}"
    escape = {"proof_key": ["gh:acme/orders:{n}", 1], "comment": "c",
              "pr_url": PR_URL, "captured_at": stamp}
    lines = [
        json.dumps({**escape, "proof_key": ["gh:acme/orders:1", 1]}),
        '{"proof_key": ["gh:acme/orders:2", 1], "comm',
        json.dumps({"raised_by": "auto-review", "finding_id": "f3",
                    "outcome": "APPLIED", "captured_at": stamp}),
        json.dumps({"proof_key": ["gh:acme/orders:4", 1], "comment": "c",
                    "pr_url": PR_URL}),
        json.dumps({"raised_by": "auto-review", "severity": "Important",
                    "outcome": "APPLIED", "captured_at": stamp}),
        json.dumps({**escape, "proof_key": ["gh:acme/orders:6", 1],
                    "captured_at": "2026-12-01T09:00:00"}),
        json.dumps({**escape, "proof_key": ["gh:acme/orders:7", 1]}),
        json.dumps(["gh:acme/orders:8", 1]),
    ]
    day_file = tmp_path / "2026-12-01.jsonl"
    day_file.write_text("\n".join(lines) + "\n")

    window = learning_window.read_window(tmp_path, now=NOW)

    assert window["complete"] is False
    assert [each["line"] for each in window["unreadable"]] == [
        2, 3, 4, 5, 6, 8]
    assert all(each["path"] == str(day_file)
               for each in window["unreadable"])
    assert all(f"{day_file}:{number}" in window["failure"]
               for number in (2, 3, 4, 5, 6, 8))
    assert sorted(each["proof_key"][0] for each in window["queued"]) == [
        "gh:acme/orders:1", "gh:acme/orders:7"]


def test_should_find_a_chat_correction_older_than_the_30_day_default_but_inside_the_window_when_cleanup_period_days_is_45(
        tmp_path):
    retained_days = json.loads(
        (CLAUDE_DIR / "settings.json").read_text())["cleanupPeriodDays"]
    spec = importlib.util.spec_from_file_location(
        "extract_session_feedback",
        SKILL_SCRIPTS / "extract-session-feedback.py")
    if spec is None or spec.loader is None:
        raise ImportError("cannot load extract-session-feedback.py")
    extractor =importlib.util.module_from_spec(spec)
    spec.loader.exec_module(extractor)
    transcript = tmp_path / "session.jsonl"
    transcript.write_text("\n".join(json.dumps(turn) for turn in [
        {"type": "user", "message": {"content": "no, use the other helper"}},
        {"type": "assistant",
         "message": {"content": [{"type": "text", "text": "ok"}]}},
        {"type": "user", "message": {"content": "and name it plainly"}},
    ]) + "\n")
    forty_four_days_ago = datetime.now(timezone.utc).timestamp() - 44 * 86400
    os.utime(transcript, (forty_four_days_ago, forty_four_days_ago))

    found_in_window = extractor.qualifying_transcripts(
        [str(tmp_path)], retained_days, None)
    found_in_default = extractor.qualifying_transcripts(
        [str(tmp_path)], 30, None)

    assert retained_days == 45
    assert found_in_window == [str(transcript)]
    assert found_in_default == []


def test_should_fail_completeness_name_the_transcript_and_still_list_every_store_learning_when_a_session_transcript_holds_a_cut_off_line(
        tmp_path):
    store = tmp_path / "store"
    for number in range(3):
        append(store, number, NOW - timedelta(days=2))
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    readable = sessions / "readable.jsonl"
    readable.write_text(json.dumps({"type": "user"}) + "\n")
    cut_off = sessions / "cut-off.jsonl"
    cut_off.write_text(json.dumps({"type": "user"}) + '\n{"type": "us')

    window = learning_window.read_window(
        store, now=NOW, transcripts=[readable, cut_off])

    assert window["complete"] is False
    assert [each["path"] for each in window["unreadable"]] == [str(cut_off)]
    assert str(cut_off) in window["failure"]
    assert str(readable) not in window["failure"]
    assert len(window["queued"]) == 3


def test_should_queue_an_escape_the_store_appended_for_a_pr_and_stay_complete_when_the_escape_carries_no_capture_time(
        tmp_path):
    store = tmp_path / "store"
    escape = {"proof_key": ["gh:acme/orders:412", 1], "comment": "c",
              "pr_url": PR_URL, "merged_sha": "9f2c1ab7"}

    learning_store.append_learning_records(
        {"learnings": [escape]}, store, now=NOW - timedelta(days=1))
    window = learning_window.read_window(
        store, weeks=3, now=NOW,
        transcripts=[transcript_aged(tmp_path, 30)])

    assert window["unreadable"] == []
    assert window["complete"] is True
    assert [each["proof_key"] for each in window["queued"]] == [
        ["gh:acme/orders:412", 1]]


def test_should_fail_completeness_and_name_the_mark_and_still_list_every_learning_when_a_capture_failure_mark_is_cut_off(
        tmp_path):
    store = tmp_path / "store"
    append(store, 1, NOW - timedelta(days=2))
    marks = store / learning_store.WRITE_FAILURES_FOLDER_NAME
    marks.mkdir()
    cut_off = marks / "cut-off.json"
    cut_off.write_text('{"finding_id": "finding-7", "pr_ur')

    window = learning_window.read_window(store, now=NOW)

    assert window["complete"] is False
    assert str(cut_off) in window["failure"]
    assert len(window["queued"]) == 1


def test_should_fail_completeness_and_name_the_day_file_when_it_is_not_valid_utf8_and_still_list_the_other_days_learnings(
        tmp_path):
    store = tmp_path / "store"
    append(store, 1, NOW - timedelta(days=2))
    corrupt = store / "2026-11-01.jsonl"
    corrupt.write_bytes(b'{"comment": "caf\xe9"}\n')

    window = learning_window.read_window(store, now=NOW)

    assert window["complete"] is False
    assert [each["path"] for each in window["unreadable"]] == [str(corrupt)]
    assert window["unreadable"][0]["line"] is None
    assert str(corrupt) in window["failure"]
    assert len(window["queued"]) == 1


def test_should_read_a_transcript_line_whole_when_a_message_holds_a_raw_line_separator_character(
        tmp_path):
    store = tmp_path / "store"
    append(store, 1, NOW - timedelta(days=2))
    transcript = tmp_path / "separator.jsonl"
    message = {"type": "user", "text": "first part second part"}
    transcript.write_text(
        json.dumps(message, ensure_ascii=False) + "\n", encoding="utf-8")

    window = learning_window.read_window(
        store, now=NOW, transcripts=[transcript])

    assert window["unreadable"] == []
    assert window["complete"] is True


def test_should_fail_completeness_and_name_the_transcript_when_it_cannot_be_opened(
        tmp_path):
    store = tmp_path / "store"
    append(store, 1, NOW - timedelta(days=2))
    gone = tmp_path / "sessions" / "deleted.jsonl"

    window = learning_window.read_window(store, now=NOW, transcripts=[gone])

    assert window["complete"] is False
    assert str(gone) in window["failure"]
    assert len(window["queued"]) == 1


def append_in_new_process(folder, number, captured, learning_outcome=None):
    record = {
        "proof_key": [f"gh:acme/orders:{number}", 1],
        "comment": f"comment {number}", "pr_url": PR_URL,
        "merged_sha": "9f2c1ab7",
        "captured_at": f"{captured:%Y-%m-%dT%H:%M:%SZ}"}
    if learning_outcome:
        record["learning_outcome"] = learning_outcome
    code = (
        "import json, sys; from datetime import datetime;"
        f"sys.path.insert(0, {str(SHARED_SCRIPTS)!r});"
        "import learning_store;"
        "record = json.loads(sys.argv[2]);"
        "learning_store.append_record(sys.argv[1], record,"
        " now=datetime.fromisoformat(record['captured_at']))")
    return subprocess.Popen(
        [sys.executable, "-c", code, str(folder), json.dumps(record)])


def test_should_keep_every_record_whole_and_leave_mid_run_captures_queued_when_two_address_runs_capture_at_once_while_outcomes_are_written(
        tmp_path):
    day = NOW - timedelta(hours=1)
    processes = [
        append_in_new_process(
            tmp_path, number, day, learning_outcome="APPLIED")
        for number in range(100, 110)]
    processes += [
        append_in_new_process(tmp_path, number, day)
        for number in range(1, 5)]
    for process in processes:
        assert process.wait(timeout=60) == 0

    window = learning_window.read_window(tmp_path, now=NOW)

    day_file = tmp_path / f"{day:%Y-%m-%d}.jsonl"
    lines = day_file.read_text().splitlines()
    assert len(lines) == 14
    assert [json.loads(line) for line in lines]
    assert window["complete"] is True
    assert sorted(each["proof_key"][0] for each in window["queued"]) == [
        f"gh:acme/orders:{number}" for number in range(1, 5)]


def transcript_aged(folder, days_old):
    path = folder / "sessions" / f"{days_old}-days.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}\n")
    stamp = (NOW - timedelta(days=days_old)).timestamp()
    os.utime(path, (stamp, stamp))
    return path


def window_over_oldest_transcript(window_days, oldest_days_old, folder):
    append(folder / "store", 1, NOW - timedelta(days=2))
    return learning_window.read_window(
        folder / "store", weeks=window_days / 7, now=NOW,
        transcripts=[transcript_aged(folder, oldest_days_old),
                     transcript_aged(folder, 1)])


def test_should_run_unclamped_and_fail_completeness_for_the_span_not_covered_when_a_window_is_older_than_the_oldest_transcript(
        tmp_path):
    store = tmp_path / "store"
    append(store, 1, NOW - timedelta(days=40))
    append(store, 2, NOW - timedelta(days=2))

    window = learning_window.read_window(
        store, weeks=45 / 7, now=NOW,
        transcripts=[transcript_aged(tmp_path, 33),
                     transcript_aged(tmp_path, 1)])

    assert len(window["queued"]) == 2
    assert window["complete"] is False
    assert window["unread_span_days"] == 12
    assert "12 days" in window["failure"]
    assert "older than the oldest transcript" in window["failure"]


def test_window_reports_a_copyable_transcript_location_and_uncovered_span(tmp_path):
    store = tmp_path / "store"
    append(store, 1, NOW - timedelta(days=2))
    transcript = transcript_aged(tmp_path, 33)
    transcript.write_text('{"type": "user"}\n{"type": "us')
    stamp = (NOW - timedelta(days=33)).timestamp()
    os.utime(transcript, (stamp, stamp))

    window = learning_window.read_window(store, weeks=45 / 7, now=NOW, transcripts=[transcript])

    assert window["complete"] is False
    assert window["unread_span_days"] == 12
    assert re.search(re.escape(f"{transcript}:2") + r"(?!\w)", window["failure"])
    assert "12 days of the window are older than the oldest transcript" in window["failure"]


@pytest.mark.parametrize("window_days, oldest_days_old, unread_days", [
    (45, 44, 1), (49, 45, 4), (45, 44.5, 1)])
def test_should_fail_completeness_for_every_started_day_the_oldest_transcript_does_not_cover(
        tmp_path, window_days, oldest_days_old, unread_days):
    window = window_over_oldest_transcript(
        window_days, oldest_days_old, tmp_path)

    assert window["unread_span_days"] == unread_days
    assert window["complete"] is False


def test_should_pass_completeness_when_the_oldest_transcript_is_as_old_as_the_window(
        tmp_path):
    covered = window_over_oldest_transcript(45, 45, tmp_path)

    assert covered["complete"] is True
    assert "unread_span_days" not in covered


def fail_a_capture_write(folder, number):
    """Run the capture script against a store whose day file for
    today is a directory, so its append fails."""
    today = datetime.now(timezone.utc)
    blocker = folder / f"{today:%Y-%m-%d}.jsonl"
    blocker.mkdir(parents=True)
    record = {"finding_id": f"finding-{number}", "outcome": "APPLIED",
              "raised_by": "pr-review", "pr": PR_URL,
              "captured_at": f"{today:%Y-%m-%dT%H:%M:%SZ}"}
    script = SHARED_SCRIPTS / "append-learning-record.py"
    result = subprocess.run(
        [sys.executable, str(script), "--learning-folder", str(folder)],
        input=json.dumps(record), capture_output=True, text=True)
    blocker.rmdir()
    return result


def test_should_fail_completeness_in_every_batch_run_until_a_run_covers_the_affected_findings_or_the_developer_acknowledges_it_when_a_capture_write_failed(
        tmp_path):
    store = tmp_path / "store"
    other_pr = "https://github.com/acme/orders/pull/999"
    assert fail_a_capture_write(store, 7).returncode == 1

    # Three days back is a past date, so this record's day file
    # never matches the blocker made for the real UTC today.
    append(store, 1, NOW - timedelta(days=3))

    first = learning_window.read_window(store, weeks=3, now=NOW)
    elsewhere = learning_window.read_window(store, pr=other_pr, now=NOW)

    for window in (first, elsewhere):
        assert window["complete"] is False
        assert "finding-7" in window["failure"]
        assert "capture write failed" in window["failure"]
    learning_store.resolve_write_failures(store, "reported", pr_url=other_pr)
    assert learning_window.read_window(store, now=NOW)["complete"] is False
    learning_store.resolve_write_failures(store, "reported", pr_url=PR_URL)
    assert learning_window.read_window(store, now=NOW)["complete"] is True

    assert fail_a_capture_write(store, 8).returncode == 1
    assert learning_window.read_window(store, now=NOW)["complete"] is False
    learning_store.resolve_write_failures(store, "acknowledged")
    assert learning_window.read_window(store, now=NOW)["complete"] is True


def test_should_list_the_older_record_as_not_queued_when_a_later_record_for_the_same_defect_replaces_it(
        tmp_path):
    append(tmp_path, 1, NOW - timedelta(days=3), comment="first words")
    append(tmp_path, 1, NOW - timedelta(days=1), comment="later words")

    window = learning_window.read_window(tmp_path, now=NOW)

    assert [each["note"] for each in window["queued"]] == ["later words"]
    assert [each["note"] for each in window["not_queued"]] == [
        "first words"]


def test_should_fail_completeness_and_count_the_whole_window_as_unread_when_a_window_is_set_and_no_transcript_is_listed(
        tmp_path):
    append(tmp_path, 1, NOW - timedelta(days=2))

    window = learning_window.read_window(tmp_path, weeks=3, now=NOW)

    assert window["complete"] is False
    assert window["unread_span_days"] == 21
    assert "no transcript" in window["failure"]
    assert len(window["queued"]) == 1


def append_finding(folder, finding_id, captured, **extra):
    record = {
        "finding_id": finding_id, "developer_note": f"note {finding_id}",
        "pr": PR_URL, "captured_at": f"{captured:%Y-%m-%dT%H:%M:%SZ}",
        **extra}
    learning_store.append_record(folder, record, now=captured)


def test_should_list_an_undecided_pre_existing_learning_as_awaiting_its_own_fix_pr_not_as_queued_inside_or_outside_the_window(
        tmp_path):
    append_finding(tmp_path, "inside", NOW - timedelta(days=2),
                   pre_existing=True)
    append_finding(tmp_path, "outside", NOW - timedelta(days=40),
                   pre_existing=True)
    append_finding(tmp_path, "normal", NOW - timedelta(days=1))

    window = learning_window.read_window(tmp_path, weeks=3, now=NOW)

    assert sorted(each["note"] for each in window["awaiting_fix_pr"]) == [
        "note inside", "note outside"]
    assert [each["note"] for each in window["queued"]] == ["note normal"]
    assert window["outside_window"] == []


def test_should_queue_the_learning_as_a_normal_one_once_its_fix_pr_records_the_same_finding(
        tmp_path):
    append_finding(tmp_path, "shared", NOW - timedelta(days=3),
                   pre_existing=True, developer_note="first words")
    append_finding(tmp_path, "shared", NOW - timedelta(days=1),
                   developer_note="fixed words")

    window = learning_window.read_window(tmp_path, now=NOW)

    assert [each["note"] for each in window["queued"]] == ["fixed words"]
    assert window["awaiting_fix_pr"] == []


SESSION_ID = "471199da-a3ef-4cbe-9259-d76cc360e1e6"
OTHER_SESSION_ID = "0b5d7c1e-82aa-4f3e-9d10-5c6e1f2a3b4c"
FEEDBACK = "the retry should not resend a taken order"


def transcript_item(tmp_path, session_id, text):
    path = tmp_path / "projects" / "-Users-x-repo" / f"{session_id}.jsonl"
    return {"transcript_path": str(path), "text": text}


def test_should_treat_a_transcript_item_as_the_stored_learning_when_its_session_and_spacing_normalized_text_match_the_feedback_text(
        tmp_path):
    store = tmp_path / "store"
    append_finding(store, "chat", NOW - timedelta(days=1),
                   feedback_text="the retry should  not resend\na taken order",
                   session_id=SESSION_ID)
    item = transcript_item(
        tmp_path, SESSION_ID, "  the retry should not resend a taken order ")

    window = learning_window.read_window(
        store, now=NOW, transcript_items=[item])

    assert window["unmatched_transcript_items"] == []


def test_should_keep_a_reworded_chat_line_as_its_own_item_even_in_the_same_session(
        tmp_path):
    store = tmp_path / "store"
    append_finding(store, "chat", NOW - timedelta(days=1),
                   feedback_text=FEEDBACK, session_id=SESSION_ID)
    item = transcript_item(
        tmp_path, SESSION_ID, "the retry should resend a taken order")

    window = learning_window.read_window(
        store, now=NOW, transcript_items=[item])

    assert window["unmatched_transcript_items"] == [item]


def test_should_keep_an_item_of_another_session_as_its_own_item_even_with_the_same_text(
        tmp_path):
    store = tmp_path / "store"
    append_finding(store, "chat", NOW - timedelta(days=1),
                   feedback_text=FEEDBACK, session_id=SESSION_ID)
    item = transcript_item(tmp_path, OTHER_SESSION_ID, FEEDBACK)

    window = learning_window.read_window(
        store, now=NOW, transcript_items=[item])

    assert window["unmatched_transcript_items"] == [item]


CODEX_SESSION_ID = "019a7c3e-5b1d-7e44-8f02-3d9a6c1b2e57"


def rollout_line(kind, payload):
    return json.dumps({"timestamp": "2026-12-01T10:00:00.000Z",
                       "type": kind, "payload": payload})


def write_codex_records(sessions_root, session_id, records, day="2026/12/01"):
    folder = Path(sessions_root) / day
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"rollout-2026-12-01T10-00-00-{session_id}.jsonl"
    lines = [rollout_line(kind, payload) for kind, payload in records]
    path.write_text("\n".join(lines) + "\n")
    return path


def write_rollout(sessions_root, session_id, user_messages=(), day="2026/12/01"):
    records = [("session_meta", {"id": session_id})]
    records.extend(("event_msg", {"type": "user_message", "message": message})
                   for message in user_messages)
    return write_codex_records(sessions_root, session_id, records, day)


def completed_codex_user_event(session_id, item_id, content):
    return "event_msg", {
        "type": "item_completed", "thread_id": session_id,
        "item": {"type": "UserMessage", "id": item_id, "content": content},
    }


def test_should_read_completed_codex_user_messages_once_per_item(tmp_path):
    original_payload = "Keep the original payload."
    error_code = "Include the error code."
    human_text = f"{original_payload}\n{error_code}"
    content = [
        {"type": "text", "text": original_payload, "text_elements": []},
        {"type": "mention", "name": "review", "path": "skills/review/SKILL.md"},
        {"type": "text", "text": error_code, "text_elements": []},
    ]
    human_event = completed_codex_user_event(CODEX_SESSION_ID, "msg-1", content)
    path = write_codex_records(tmp_path, CODEX_SESSION_ID, [
        ("session_meta", {"id": CODEX_SESSION_ID}),
        ("event_msg", {"type": "user_message", "message": "Keep the legacy feedback."}),
        ("response_item", {"type": "message", "role": "user", "content": [
            {"type": "input_text", "text": "<environment_context />"},
            {"type": "input_text", "text": human_text},
        ]}),
        human_event,
        human_event,
        completed_codex_user_event(OTHER_SESSION_ID, "msg-other", content),
        completed_codex_user_event(CODEX_SESSION_ID, "msg-2", content),
    ])

    items = learning_window.codex_transcript_items(tmp_path)

    assert items == [
        {"transcript_path": str(path), "session_id": CODEX_SESSION_ID, "text": text}
        for text in ["Keep the legacy feedback.", human_text, human_text]
    ]


def test_should_skip_user_messages_replayed_before_a_codex_childs_history(
        tmp_path):
    write_codex_records(tmp_path, CODEX_SESSION_ID, [
        ("session_meta", {"id": CODEX_SESSION_ID, "subagent_history_start_ordinal": 3}),
        ("event_msg", {"type": "user_message", "message": "Feedback copied from the parent."}),
        ("event_msg", {"type": "user_message", "message": "Feedback in the child."}),
    ])

    items = learning_window.codex_transcript_items(tmp_path)

    assert [item["text"] for item in items] == ["Feedback in the child."]


def test_should_name_the_codex_rollout_with_malformed_completed_user_content(
        tmp_path):
    usage_report_codex = importlib.import_module("usage_report_codex")
    event = completed_codex_user_event(CODEX_SESSION_ID, "msg-1", [
        {"type": "text", "text": None},
    ])
    path = write_codex_records(tmp_path, CODEX_SESSION_ID, [
        ("session_meta", {"id": CODEX_SESSION_ID}), event,
    ])

    with pytest.raises(usage_report_codex.CodexLayoutError, match=path.name):
        learning_window.codex_transcript_items(tmp_path)


def test_should_count_a_record_written_in_a_codex_session_and_its_rollout_copy_of_the_same_text_once(
        tmp_path):
    store = tmp_path / "store"
    sessions = tmp_path / "codex-sessions"
    append_finding(store, "chat", NOW - timedelta(days=1),
                   feedback_text=FEEDBACK, session_id=CODEX_SESSION_ID)
    write_rollout(sessions, CODEX_SESSION_ID, [FEEDBACK])

    items = learning_window.codex_transcript_items(sessions)
    window = learning_window.read_window(
        store, now=NOW, transcript_items=items)
    counts = learning_window.completeness_counts(window)

    assert len(items) == 1
    assert window["unmatched_transcript_items"] == []
    assert counts["items"] == 1


def test_should_read_a_missing_codex_sessions_folder_as_zero_codex_sessions(
        tmp_path):
    items = learning_window.codex_transcript_items(tmp_path / "no-sessions")

    assert items == []


def test_should_fail_loudly_naming_the_file_on_a_rollout_file_in_an_unknown_layout(
        tmp_path):
    sessions = tmp_path / "codex-sessions"
    path = write_rollout(sessions, CODEX_SESSION_ID, [FEEDBACK])
    path.write_text('{"unexpected": "layout"}\n')

    with pytest.raises(Exception, match=path.name):
        learning_window.codex_transcript_items(sessions)


def test_should_fail_loudly_naming_the_file_on_a_rollout_whose_session_meta_has_no_id(
        tmp_path):
    usage_report_codex = importlib.import_module("usage_report_codex")
    sessions = tmp_path / "codex-sessions"
    path = write_rollout(sessions, CODEX_SESSION_ID, [FEEDBACK])
    path.write_text(rollout_line("session_meta", {}) + "\n")

    with pytest.raises(usage_report_codex.CodexLayoutError, match=path.name):
        learning_window.codex_transcript_items(sessions)


def test_should_not_list_a_chat_line_restating_another_prs_stored_learning_as_unmatched_in_a_one_pr_run(
        tmp_path):
    other_pr = "https://github.com/acme/orders/pull/999"
    append_finding(tmp_path, "mine", NOW - timedelta(days=1))
    append_finding(tmp_path, "theirs", NOW - timedelta(days=1),
                   pr=other_pr, feedback_text=FEEDBACK,
                   session_id=SESSION_ID)
    item = transcript_item(tmp_path, SESSION_ID, FEEDBACK)

    window = learning_window.read_window(
        tmp_path, pr=PR_URL, now=NOW, transcript_items=[item])

    assert window["unmatched_transcript_items"] == []


def test_should_return_every_window_key_with_an_empty_list_when_the_store_is_missing(
        tmp_path):
    window = learning_window.read_window(tmp_path / "never-created", now=NOW)

    for key in ("queued", "outside_window", "awaiting_fix_pr", "decided",
                "held_by_another_run", "leftovers"):
        assert window[key] == []


def test_names_the_unknown_transcript_option_when_opening_a_learning_window(tmp_path):
    options = {"transcritps": [tmp_path / "session.jsonl"]}

    with pytest.raises(TypeError, match="unexpected keyword argument 'transcritps'"):
        learning_window.read_window(tmp_path, **options)


def test_should_skip_an_old_layout_rollout_last_written_before_the_window_and_still_read_the_rollouts_inside_it(
        tmp_path):
    sessions = tmp_path / "codex-sessions"
    old = write_rollout(sessions, "old-session", [FEEDBACK], day="2025/06/01")
    old.write_text('{"id": "old-session", "timestamp": "2025-06-01"}\n')
    long_ago = (NOW - timedelta(days=100)).timestamp()
    os.utime(old, (long_ago, long_ago))
    write_rollout(sessions, CODEX_SESSION_ID, [FEEDBACK])
    window_start = (NOW - timedelta(weeks=3)).timestamp()

    items = learning_window.codex_transcript_items(
        sessions, since_epoch=window_start)

    assert [each["session_id"] for each in items] == [CODEX_SESSION_ID]


def test_should_still_fail_loudly_on_an_unknown_layout_rollout_written_inside_the_window(
        tmp_path):
    sessions = tmp_path / "codex-sessions"
    path = write_rollout(sessions, CODEX_SESSION_ID, [FEEDBACK])
    path.write_text('{"unexpected": "layout"}\n')
    window_start = (NOW - timedelta(weeks=3)).timestamp()
    os.utime(path, (NOW.timestamp(), NOW.timestamp()))

    with pytest.raises(Exception, match=path.name):
        learning_window.codex_transcript_items(
            sessions, since_epoch=window_start)


def test_should_count_queued_decided_and_outside_window_learnings_over_the_same_window_the_run_lists(
        tmp_path):
    store = tmp_path / "store"
    for number in range(2):
        append_finding(store, f"queued-{number}", NOW - timedelta(days=2))
    append_finding(store, "old", NOW - timedelta(days=40))
    append_finding(store, "decided-applied", NOW - timedelta(days=3),
                   learning_outcome="APPLIED")
    append_finding(store, "decided-landed", NOW - timedelta(days=3),
                   learning_outcome="change landed",
                   landed_at="2026-11-30T10:00:00Z")
    item = transcript_item(tmp_path, SESSION_ID, FEEDBACK)
    window = learning_window.read_window(
        store, weeks=3, now=NOW, transcripts=[transcript_aged(tmp_path, 22)],
        transcript_items=[item])

    counts = learning_window.completeness_counts(window)

    assert counts["queued"] == 2
    assert counts["decided"] == 2
    assert counts["outside_window"] == 1
    assert counts["landed_without_date"] == 0
    assert counts["unmatched_transcript_items"] == 1
    assert counts["complete"] is True


def test_should_count_three_items_not_four_when_a_marker_runs_three_records_and_that_sessions_chat_both_hold_item_one(
        tmp_path):
    store = tmp_path / "store"
    texts = [FEEDBACK, "the retry should log the order id",
             "the retry should wait before resending"]
    for number, text in enumerate(texts):
        append_finding(store, f"marker-{number}", NOW - timedelta(days=1),
                       feedback_text=text, session_id=SESSION_ID,
                       written_by="address-ai-comments")
    window = learning_window.read_window(
        store, now=NOW,
        transcript_items=[transcript_item(tmp_path, SESSION_ID, FEEDBACK)])

    counts = learning_window.completeness_counts(window)

    assert counts["items"] == 3
    assert counts["unmatched_transcript_items"] == 0


def test_should_fail_completeness_naming_the_finding_when_a_landed_learning_has_no_landing_date(
        tmp_path):
    store = tmp_path / "store"
    append_finding(store, "finding-no-date", NOW - timedelta(days=2),
                   learning_outcome="change landed")
    window = learning_window.read_window(store, now=NOW)

    counts = learning_window.completeness_counts(window)

    assert window["complete"] is True
    assert counts["landed_without_date"] == 1
    assert counts["complete"] is False
    assert "finding-no-date" in counts["failure"]


def store_bytes(folder):
    return {each.name: each.read_bytes()
            for each in sorted(Path(folder).glob("*.jsonl"))}


def test_should_list_the_queued_learnings_of_other_prs_as_leftovers_in_a_one_pr_run_and_leave_them_queued(
        tmp_path):
    other_pr = "https://github.com/acme/orders/pull/999"
    append_finding(tmp_path, "mine", NOW - timedelta(days=1))
    append_finding(tmp_path, "theirs-1", NOW - timedelta(days=2),
                   pr=other_pr)
    append_finding(tmp_path, "theirs-2", NOW - timedelta(days=3),
                   pr=other_pr)
    append_finding(tmp_path, "theirs-decided", NOW - timedelta(days=3),
                   pr=other_pr, learning_outcome="change landed")
    before = store_bytes(tmp_path)

    first = learning_window.read_window(tmp_path, pr=PR_URL, now=NOW)
    second = learning_window.read_window(tmp_path, pr=PR_URL, now=NOW)

    assert [each["note"] for each in first["queued"]] == ["note mine"]
    assert [sorted(each["note"] for each in group["learnings"])
            for group in first["leftovers"]] == [
        ["note theirs-1", "note theirs-2"]]
    assert second["leftovers"] == first["leftovers"]
    assert store_bytes(tmp_path) == before
    counts = learning_window.completeness_counts(first)
    assert counts["leftovers"] == 2
    assert counts["items"] == 3


def test_should_list_an_outcome_record_with_pr_12_and_an_escape_record_with_the_same_prs_url_as_one_pr(
        tmp_path):
    append_finding(tmp_path, "outcome-record", NOW - timedelta(days=1),
                   pr=12)
    append(tmp_path, 7, NOW - timedelta(days=1),
           pr_url="https://github.com/acme/orders/pull/12")

    window = learning_window.read_window(tmp_path, pr=PR_URL, now=NOW)

    assert [(group["pr"], len(group["learnings"]))
            for group in window["leftovers"]] == [(12, 2)]


def test_should_list_two_repos_prs_with_the_same_number_as_two_leftover_groups(
        tmp_path):
    append_finding(tmp_path, "repo-a", NOW - timedelta(days=1),
                   pr="https://github.com/owner/repo-a/pull/12")
    append_finding(tmp_path, "repo-b", NOW - timedelta(days=1),
                   pr="https://github.com/owner/repo-b/pull/12")

    window = learning_window.read_window(tmp_path, pr=PR_URL, now=NOW)

    assert [[each["note"] for each in group["learnings"]]
            for group in window["leftovers"]] == [
        ["note repo-a"], ["note repo-b"]]


def test_should_leave_another_repo_s_pr_with_the_same_number_out_of_a_one_pr_run(
        tmp_path):
    append(tmp_path, 8, NOW - timedelta(days=1))
    append(tmp_path, 9, NOW - timedelta(days=1),
           pr_url="https://github.com/acme/billing/pull/412")

    window = learning_window.read_window(tmp_path, pr=PR_URL, now=NOW)

    assert [each["proof_key"][0] for each in window["queued"]] == [
        "gh:acme/orders:8"]
    assert [len(group["learnings"]) for group in window["leftovers"]] == [1]


def test_should_append_one_claim_record_per_cluster_awaiting_approval_with_the_learnings_finding_identities_the_session_id_and_an_expiry_24_hours_on(
        tmp_path):
    learning_sources = importlib.import_module("learning_sources")
    clusters = [
        [{"finding_id": "finding-retry-resend"},
         {"finding_id": "finding-late-ack"}],
        [{"finding_id": "finding-stale-cache"}],
    ]

    learning_window.claim_clusters(
        tmp_path, clusters, session_id="6f1c0d2e-session", now=NOW)

    claims = learning_sources.list_claims(tmp_path)
    assert [(each["finding_keys"], each["session_id"],
             each["claimed_at"], each["expires_at"])
            for each in claims] == [
        ([["finding-retry-resend", None], ["finding-late-ack", None]],
         "6f1c0d2e-session", "2026-12-02T09:30:00Z",
         "2026-12-03T09:30:00Z"),
        ([["finding-stale-cache", None]], "6f1c0d2e-session",
         "2026-12-02T09:30:00Z", "2026-12-03T09:30:00Z")]
    assert {each["kind"] for each in claims} == {"claim"}


def test_should_skip_the_learnings_under_another_runs_unexpired_unclosed_claim_and_report_them_as_held_by_another_run(
        tmp_path):
    append_finding(tmp_path, "finding-held", NOW - timedelta(days=1))
    append_finding(tmp_path, "finding-free", NOW - timedelta(days=1))
    learning_window.claim_clusters(
        tmp_path, [[{"finding_id": "finding-held"}]],
        session_id="other-run-session", now=NOW - timedelta(hours=2))

    window = learning_window.read_window(tmp_path, now=NOW)

    assert [each["finding_id"] for each in window["queued"]] == [
        "finding-free"]
    assert [each["finding_id"]
            for each in window["held_by_another_run"]] == [
        "finding-held"]


def test_should_hold_only_the_escape_a_claim_names_not_every_other_escape_that_has_no_finding_id(
        tmp_path):
    append(tmp_path, 1, NOW - timedelta(days=1))
    append(tmp_path, 2, NOW - timedelta(days=1))
    [claimed] = [each for each in learning_window.read_window(
        tmp_path, now=NOW)["queued"]
        if each["proof_key"][0].endswith(":1")]
    learning_window.claim_clusters(
        tmp_path, [[claimed]], session_id="other-run-session",
        now=NOW - timedelta(hours=2))

    window = learning_window.read_window(tmp_path, now=NOW)

    assert [each["proof_key"][0] for each in window["queued"]] == [
        "gh:acme/orders:2"]
    assert [each["proof_key"][0]
            for each in window["held_by_another_run"]] == [
        "gh:acme/orders:1"]


def test_should_ignore_a_claim_whose_expiry_has_passed(tmp_path):
    append_finding(tmp_path, "finding-lapsed", NOW - timedelta(days=3))
    learning_window.claim_clusters(
        tmp_path, [[{"finding_id": "finding-lapsed"}]],
        session_id="other-run-session", now=NOW - timedelta(hours=25))

    window = learning_window.read_window(tmp_path, now=NOW)

    assert [each["finding_id"] for each in window["queued"]] == [
        "finding-lapsed"]
    assert window["held_by_another_run"] == []


def test_should_ignore_a_claim_the_claiming_runs_outcome_records_have_closed(
        tmp_path):
    for finding_id in ("finding-closed", "finding-open",
                       "finding-closed-by-other"):
        append_finding(tmp_path, finding_id, NOW - timedelta(days=3))
    learning_window.claim_clusters(
        tmp_path,
        [[{"finding_id": "finding-closed"}, {"finding_id": "finding-open"},
          {"finding_id": "finding-closed-by-other"}]],
        session_id="claiming-run-session", now=NOW - timedelta(hours=3))
    append_finding(tmp_path, "finding-closed", NOW - timedelta(hours=2),
                   learning_outcome="change landed",
                   session_id="claiming-run-session")
    append_finding(tmp_path, "finding-closed-by-other",
                   NOW - timedelta(hours=2),
                   learning_outcome="change landed",
                   session_id="another-run-session")
    for finding_id in ("finding-closed", "finding-closed-by-other"):
        append_finding(tmp_path, finding_id, NOW - timedelta(hours=1))

    window = learning_window.read_window(tmp_path, now=NOW)

    assert [each["finding_id"] for each in window["queued"]] == [
        "finding-closed"]
    assert sorted(each["finding_id"]
                  for each in window["held_by_another_run"]) == [
        "finding-closed-by-other", "finding-open"]


def test_should_hold_every_learning_named_by_any_unexpired_claim_when_two_claims_overlap(
        tmp_path):
    append_finding(tmp_path, "finding-shared", NOW - timedelta(days=1))
    append_finding(tmp_path, "finding-only-later", NOW - timedelta(days=1))
    learning_window.claim_clusters(
        tmp_path, [[{"finding_id": "finding-shared"}]],
        session_id="earlier-run-session", now=NOW - timedelta(hours=5))
    learning_window.claim_clusters(
        tmp_path,
        [[{"finding_id": "finding-shared"},
          {"finding_id": "finding-only-later"}]],
        session_id="later-run-session", now=NOW - timedelta(hours=2))

    window = learning_window.read_window(tmp_path, now=NOW)

    assert window["queued"] == []
    assert [each["finding_id"]
            for each in window["held_by_another_run"]] == [
        "finding-shared", "finding-only-later"]

