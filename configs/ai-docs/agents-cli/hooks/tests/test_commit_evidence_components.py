from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path
from shlex import split

import pytest


@pytest.fixture(autouse=True)
def hooks_import_path(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))


def test_capture_reader_keeps_text_blocks_in_transcript_order():
    capture_calls = import_module("lib.tdd_commit_evidence.capture_calls")
    timestamp = "2026-11-16T14:30:00Z"
    block = {"content": [{"text": "first"}, None, {"text": "second"}]}
    records = [{"type": "user", "message": {"content": [None, block]}, "timestamp": timestamp}]

    assert list(capture_calls.iter_content_blocks(records)) == [("user", block, timestamp)]
    assert capture_calls.get_result_text(block) == "first\nsecond"
    assert capture_calls.get_result_text({"content": 12}) == ""


def test_red_log_receipt_list_reports_the_missing_path():
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    problem = captured_evidence.get_unnamed_log_problem("git commit -m 'RED log: /tmp/one.txt'", [
        "/tmp/one.txt", "/tmp/two.txt",
    ])

    assert problem is not None and "(/tmp/two.txt)" in problem
    assert captured_evidence.get_unnamed_log_problem("git commit -m 'RED log: /tmp/one.txt'", ["/tmp/one.txt"]) is None


def test_search_arguments_are_data_only_for_a_single_plain_search():
    command_screen = import_module("lib.tdd_commit_evidence.command_screen")

    assert command_screen.is_plain_search("rg 'git commit' notes.md") is True
    assert command_screen.is_plain_search("printf 'git commit' && rg 'git commit' notes.md") is False


def test_staged_paths_require_the_entire_guard_chain_in_the_same_repository():
    commit_paths = import_module("lib.tdd_commit_evidence.commit_paths")
    good = "git -C repo diff --cached --quiet && git -C repo add test_report.py && git -C repo commit -m 'Check report'"

    assert commit_paths.get_committed_paths(good) == ("repo", ["test_report.py"])
    assert commit_paths.get_committed_paths(good.replace("-C repo add", "-C other add")) is None


CHECK_EMPTY_INDEX = "git diff --cached --quiet"
STAGE_README = "git add README.md"
COMMIT_DOCS = "git commit -m 'Update guides'"
GIT_STATUS = "git status"


@pytest.mark.parametrize(("commands", "expected_paths"), [
    pytest.param((CHECK_EMPTY_INDEX, STAGE_README, COMMIT_DOCS), ["README.md"], id="guarded-commit"),
    pytest.param(("git diff --quiet", STAGE_README, COMMIT_DOCS), None, id="checks-working-tree"),
    pytest.param((CHECK_EMPTY_INDEX, GIT_STATUS, COMMIT_DOCS), None, id="missing-add"),
    pytest.param((CHECK_EMPTY_INDEX, STAGE_README, GIT_STATUS), None, id="missing-commit"),
    pytest.param((STAGE_README,), ["README.md"], id="standalone-add"),
    pytest.param((GIT_STATUS,), None, id="standalone-status"),
    pytest.param((STAGE_README, COMMIT_DOCS), None, id="missing-index-check"),
    pytest.param(
        (CHECK_EMPTY_INDEX, STAGE_README, "git add CONTRIBUTING.md", COMMIT_DOCS),
        None,
        id="extra-staging-step",
    ),
    pytest.param(
        (CHECK_EMPTY_INDEX, STAGE_README, "git commit -a -m 'Update guides'"),
        None,
        id="commit-stages-tracked-files",
    ),
])
def test_prose_paths_come_from_a_standalone_add_or_a_guarded_commit(commands, expected_paths):
    commit_paths = import_module("lib.tdd_commit_evidence.commit_paths")
    segments = [split(command) for command in commands]

    assert commit_paths.get_prose_call_paths(segments) == expected_paths


def test_dependency_loader_reports_an_unloadable_artifact(tmp_path):
    dependencies = import_module("lib.tdd_commit_evidence.dependencies")

    with pytest.raises(ImportError, match="cannot load fixture"):
        dependencies.load_module("fixture", tmp_path / "missing.txt")


def test_dependency_loader_executes_the_file_under_the_requested_name(tmp_path):
    dependencies = import_module("lib.tdd_commit_evidence.dependencies")
    path = tmp_path / "example-dependency.py"
    path.write_text("LOADED_AS = __name__\n", encoding="utf-8")

    module = dependencies.load_module("example_dependency", path)

    assert module.__name__ == "example_dependency"
    assert vars(module)["LOADED_AS"] == "example_dependency"


def test_the_latest_attempt_excludes_proof_from_the_closed_attempt():
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")
    previous_red = ("RED", "first red", "body")
    previous_green = ("GREEN", "first green", "body")
    latest_red = ("RED", "second red", "body")

    assert evidence_entries.get_latest_attempt([previous_red, previous_green, latest_red]) == [latest_red]


def test_the_first_attempt_keeps_all_proof_records_before_green():
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")
    proofs = [
        ("RED", "failed parser case", ""),
        ("RED", "failed output case", ""),
        ("NEVER-RED", "existing error case", ""),
    ]

    assert evidence_entries.get_latest_attempt([*proofs, ("GREEN", "all cases pass", "")]) == proofs


@pytest.mark.parametrize(("header", "expected"), [
    ("Mon Nov 16 11:18:55 -03 2026", "2026-11-16T14:18:55+00:00"),
    ("Mon Nov 16 14:18:55 UTC 2026", "2026-11-16T14:18:55+00:00"),
    ("Mon Nov  9 19:48:11 +05:30 2026", "2026-11-09T14:18:11+00:00"),
    ("2026-11-16T14:18:55.250Z", "2026-11-16T14:18:55.250+00:00"),
    ("2026-11-16T14:18:55.250+0530", "2026-11-16T08:48:55.250+00:00"),
])
def test_entry_header_time_preserves_the_instant_across_formats(header, expected):
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")

    stamp = evidence_entries.get_entry_time(header)

    assert stamp is not None
    assert stamp.astimezone(timezone.utc) == datetime.fromisoformat(expected)


@pytest.mark.parametrize("header", [
    "Mon Nov 16 14:18:55 unknown 2026",
    "Mon Nov 32 14:18:55 UTC 2026",
    "2026-13-16T14:18:55Z",
    "2026-11-16T14:18:55.250.9Z",
])
def test_unreadable_entry_header_has_no_time(header):
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")

    assert evidence_entries.get_entry_time(header) is None


def test_entry_header_without_an_offset_uses_local_time():
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")
    local_stamp = datetime(2026, 11, 16, 14, 18, 55)

    assert evidence_entries.get_entry_time(f"RED {local_stamp.isoformat()}") == local_stamp.astimezone()


def test_transcript_start_uses_the_earliest_valid_timestamp():
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")
    records = [
        {"timestamp": "2026-11-16T14:30:00Z"},
        {"timestamp": "partial"},
        {"timestamp": "2026-11-16T10:28:00-04:00"},
        {"timestamp": "2026-11-16T14:29:00Z"},
    ]

    assert evidence_entries.get_run_start(records) == datetime(2026, 11, 16, 14, 28, tzinfo=timezone.utc).timestamp()
    assert evidence_entries.get_run_start([{}, {"timestamp": "partial"}]) is None


def test_script_operand_detection_uses_command_positions():
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")

    assert script_operands.get_scripts(["bash", "./verify.sh"]) == ["./verify.sh"]
    assert script_operands.get_scripts(["printf", "%s", "./verify.sh"]) == []


def test_the_shell_reader_preserves_quoted_words_across_chain_steps():
    shell_words = import_module("lib.tdd_commit_evidence.shell_words")

    assert shell_words.get_chain_segments("git add 'two words.py' && git status") == [
        ["git", "add", "two words.py"], ["git", "status"],
    ]
    assert shell_words.get_chain_segments("git add 'unterminated && git status") is None
