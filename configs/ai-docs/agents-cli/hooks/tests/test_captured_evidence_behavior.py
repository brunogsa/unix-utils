from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def captured_evidence(monkeypatch):
    hooks_tests = Path(__file__).resolve().parent
    monkeypatch.syspath_prepend(str(hooks_tests.parent))
    monkeypatch.syspath_prepend(str(hooks_tests))
    return import_module("lib.tdd_commit_evidence.captured_evidence")


@pytest.mark.parametrize("ending", ["open", "closed", "unstamped-red"])
def test_latest_attempt_keeps_stamped_and_vouched_reds_but_drops_abandoned_reds(
    tmp_path, captured_evidence, capture_records, ending,
):
    support = import_module("tdd_commit_evidence_test_support")
    first = support.RED_ENTRY
    red_template = support.RED_ENTRY_WITHOUT_LOG_DIGEST
    vouched = support.with_log_digest(red_template.replace("11:18:55", "11:19:05"))
    abandoned = support.with_log_digest(red_template.replace("11:18:55", "11:19:15"))
    last = support.with_log_digest(red_template.replace("11:18:55", "11:19:25"))
    never_red = support.GREEN_ENTRY.replace("11:20:49", "11:19:35").replace("=== GREEN", "=== NEVER-RED")
    trailing = support.with_log_digest(red_template.replace("11:18:55", "11:20:00"))
    first_log = support.write_dated_file(tmp_path / "parser.log", support.raw_log_text(first))
    last_log = support.write_dated_file(tmp_path / "serializer.log", support.raw_log_text(last))
    vouched_log = support.write_dated_file(tmp_path / "verifier.log", support.raw_log_text(vouched))
    records = [
        *capture_records(entry=first, call_id="parser", command="pytest tests/test_parser.py", log_path=first_log),
        *capture_records(entry=last, call_id="serializer", command="pytest tests/test_serializer.py", log_path=last_log),
        *capture_records(entry=never_red, call_id="existing", command="pytest tests/test_existing.py"),
    ]
    vouched_logs = {vouched: captured_evidence.red_proof.RedVouch(
        str(vouched_log), datetime(2026, 11, 16, 14, 19, 10, tzinfo=timezone.utc),
    )}
    live_text = first + vouched + last + never_red
    evidence_text = first + vouched + abandoned + last + never_red
    expected_reds = [(first, first_log), (vouched, vouched_log), (last, last_log)]
    closing_text = ""
    if ending == "closed":
        closing_text = support.GREEN_ENTRY
        launch, finish = capture_records(entry=closing_text, call_id="green", command="pytest tests/")
        launch["timestamp"] = "2026-11-16T14:20:20Z"
        records.extend([launch, finish])
    elif ending == "unstamped-red":
        evidence_text += trailing
        live_text += trailing
        expected_reds.append((trailing, None))

    evidence = tmp_path / "evidence.md"
    evidence.write_text(evidence_text + closing_text, encoding="utf-8")
    entries = captured_evidence.get_entries(evidence_text + closing_text)
    expected_live = captured_evidence.get_entries(live_text)
    assert captured_evidence.get_live_attempt(entries, records, vouched_logs) == expected_live
    assert captured_evidence.get_checked_entries(entries, records, vouched_logs) == captured_evidence.get_entries(
        live_text + closing_text,
    )
    expected_captures = []
    for text, log_path in expected_reds:
        _, header, body = captured_evidence.get_entries(text)[0]
        expected_captures.append((header, body, str(log_path) if log_path is not None else None))
    assert captured_evidence.get_red_captures(evidence, records, vouched_logs) == expected_captures

    problem = captured_evidence.get_stamp_problem(evidence, records, vendor="claude", vouched_logs=vouched_logs)
    if ending == "unstamped-red":
        assert problem is not None
        assert trailing.splitlines()[0] in problem
        assert "matches no evidence-stamp line" in problem
    else:
        assert problem is None


def test_only_unstamped_red_entries_with_a_digest_and_readable_date_are_vouchable(
    tmp_path, captured_evidence, capture_records,
):
    support = import_module("tdd_commit_evidence_test_support")
    stamped = support.RED_ENTRY
    unstamped = support.RED_ENTRY.replace("11:18:55", "11:19:05")
    missing_digest = support.RED_ENTRY_WITHOUT_LOG_DIGEST.replace("11:18:55", "11:19:15")
    unreadable_date = support.RED_ENTRY.replace("Mon Nov 16 11:18:55 -03 2026", "unreadable-date")
    never_red = support.RED_ENTRY.replace("=== RED", "=== NEVER-RED").replace("11:18:55", "11:19:35")
    evidence = tmp_path / "evidence.md"
    evidence.write_text(stamped + unstamped + missing_digest + unreadable_date + never_red, encoding="utf-8")
    records = capture_records(entry=stamped, call_id="parser", command="pytest tests/test_parser.py")

    assert captured_evidence.get_unstamped_red_entries(evidence, records) == [
        captured_evidence.red_proof.RedEntry(
            unstamped, support.recorded_log_digest(unstamped), datetime(2026, 11, 16, 14, 19, 5, tzinfo=timezone.utc),
        ),
    ]


def test_raw_log_diagnostics_list_every_missing_path(captured_evidence):
    command = "git commit -m 'RED output: /tmp/parser.log'"
    log_paths = ["/tmp/parser.log", "/tmp/serializer.log", "/tmp/formatting.log"]

    assert captured_evidence.get_unnamed_log_problem(command, log_paths) == (
        "but its message names no raw log of its RED run (/tmp/serializer.log, /tmp/formatting.log); "
        "name each log path in a -m paragraph"
    )


def test_digest_diagnostic_requires_every_recorded_digest_and_explains_the_pin(captured_evidence):
    first_digest = "a" * 64
    second_digest = "b" * 64
    captures = [
        ("first RED", f"\nlog-sha256: {first_digest}\nexit: 1\n", "/tmp/parser.log"),
        ("second RED", "\nexit: 1\n", None),
        ("third RED", f"\nlog-sha256: {second_digest}\nexit: 1\n", "/tmp/serializer.log"),
    ]
    command = "git commit -m 'test: prove RED'"

    assert captured_evidence.get_unpinned_digest_problem(command, captures) == (
        f"but its message pins no sha256 of its raw log (RED sha256: {first_digest}, RED sha256: {second_digest}); "
        "put each such line in a -m paragraph right after its `RED output:` line, since the GREEN step trusts "
        "this RED entry only through it"
    )
    pinned_command = f"{command} -m 'RED sha256: {first_digest}' -m 'RED sha256: {second_digest}'"
    assert captured_evidence.get_unpinned_digest_problem(pinned_command, captures) is None


@pytest.mark.parametrize(("role", "proof_in_message", "expected"), [
    pytest.param("tdd-red-verifier", (True, True), None, id="verifier-pins-red"),
    pytest.param("tdd-red-verifier", (True, False), "digest", id="verifier-missing-digest"),
    pytest.param("tdd-green-coder", (True, False), None, id="green-coder-does-not-pin"),
    pytest.param("tdd-green-coder", (False, True), "log", id="green-coder-missing-log"),
])
def test_red_commit_requires_named_raw_logs_and_verifier_pins(
    tmp_path, captured_evidence, role, proof_in_message, expected,
):
    names_log, pins_digest = proof_in_message
    support = import_module("tdd_commit_evidence_test_support")
    evidence = tmp_path / "evidence.md"
    evidence.write_text(support.RED_ENTRY, encoding="utf-8")
    test_file = "tests/test_parser.py"
    support.write_dated_file(tmp_path / test_file, "def test_parser(): pass\n")
    log_path = str(tmp_path / "parser.log")
    digest = support.recorded_log_digest(support.RED_ENTRY)
    _, header, body = captured_evidence.get_entries(support.RED_ENTRY)[0]
    captures = [(header, body, log_path)]
    message = "git commit -m 'test: parser proof'"
    if names_log:
        message += f" -m 'RED output: {log_path}'"
    if pins_digest:
        message += f" -m 'RED sha256: {digest}'"
    command = f"{message} -- {test_file}"

    problem = captured_evidence.get_red_commit_problem(evidence, captures, command, str(tmp_path), role)

    if expected == "digest":
        assert problem is not None and f"pins no sha256 of its raw log (RED sha256: {digest})" in problem
    elif expected == "log":
        assert problem is not None and f"names no raw log of its RED run ({log_path})" in problem
    else:
        assert problem is None
