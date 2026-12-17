from importlib import import_module
from pathlib import Path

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
