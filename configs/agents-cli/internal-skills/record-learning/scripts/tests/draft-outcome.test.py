import importlib.util
import io
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "draft-outcome.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
PR = "https://github.com/example/project/pull/12"
MARK = {"pr": PR, "review_id": 12, "comment_id": 42, "reviewed_commit": "123",
        "original_finding": "First version", "feedback_text": "AI? Which caller?",
        "answer": "Checkout calls it.", "resolution": "answered", "evidence": "shop.py:3"}


def invoke(folder, action, data=None, *args):
    result = run_python_cli(SCRIPT, action, *args, "--learning-folder", folder, stdin=json.dumps(data))
    result.check_returncode()
    return json.loads(result.stdout)


def invoke_process(folder, action, data=None, *args):
    result = subprocess.run([sys.executable, SCRIPT, action, *args,
                             "--learning-folder", folder], input=json.dumps(data),
                            text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


@pytest.fixture
def draft_command(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("draft-outcome", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def run(action, data=None, *args):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(data)))
        monkeypatch.setattr(sys, "argv", [str(SCRIPT), action, *args, "--learning-folder", str(tmp_path)])
        module.main()
        return json.loads(capsys.readouterr().out)

    return run


def test_repeated_capture_and_completion_keep_one_verified_answer(tmp_path):
    first = invoke_process(tmp_path, "capture", MARK)
    assert invoke(tmp_path, "capture", MARK) == first
    assert invoke(tmp_path, "pending", None, PR) == [first]
    completed = invoke(tmp_path, "complete", first)
    assert invoke(tmp_path, "pending", None, PR) == []
    assert invoke(tmp_path, "complete", first) == completed
    assert completed["feedback_text"] == MARK["feedback_text"]
    assert completed["answer"] == MARK["answer"]
    assert completed["original_finding"] == MARK["original_finding"]
    assert len(next(tmp_path.glob("*.jsonl")).read_text().splitlines()) == 1


def test_distinct_annotation_occurrences_and_revised_findings_survive(tmp_path):
    records = [MARK, {**MARK, "occurrence": 2}, {**MARK, "comment_id": None},
               {**MARK, "original_finding": "Revised version"}]
    receipts = [invoke(tmp_path, "capture", mark) for mark in records]
    assert len({r["finding_id"] for r in receipts}) == len(records)


def test_retry_after_held_feedback_keeps_history_and_exact_edits(tmp_path):
    held = invoke(tmp_path, "complete", {
        **invoke(tmp_path, "capture", MARK), "resolution": "held",
    })
    intent = {
        "marked_body": "AI? Which caller?\nPlease keep this note.",
        "expected_body": "Please keep this note.",
        "requested_operation": "edit",
        "target_comment_id": 41,
        "target_marked_body": "The caller is missing.",
        "target_expected_body": "Checkout calls it.",
        "target_requested_operation": "edit",
        "source_first": False,
    }
    retry_mark = {**MARK, **intent}

    retry = invoke(tmp_path, "capture", retry_mark)
    assert retry["finding_id"] != held["finding_id"]
    assert {key: retry[key] for key in intent} == intent
    assert invoke(tmp_path, "capture", retry_mark) == retry
    assert invoke(tmp_path, "pending", None, PR) == [retry]

    verified = invoke(tmp_path, "complete", retry)
    assert invoke(tmp_path, "capture", retry_mark) == verified
    assert invoke(tmp_path, "pending", None, PR) == []
    assert invoke(tmp_path, "complete", held) == held
    entries = [json.loads(line) for day in sorted(tmp_path.glob("*.jsonl"))
               for line in day.read_text().splitlines()]
    assert entries == [held, verified]


def test_recovery_after_queue_append_finishes_receipt_without_a_duplicate(tmp_path, draft_command):
    captured = draft_command("capture", MARK)
    assert draft_command("pending", None, PR) == [captured]
    verified = draft_command("complete", captured)
    receipt_path = next((tmp_path / "draft-feedback").glob("*.json"))
    receipt_path.write_text(json.dumps(captured))
    assert draft_command("complete", captured) == verified
    assert draft_command("pending", None, PR) == []
    assert json.loads(receipt_path.read_text()) == verified
    assert len(next(tmp_path.glob("*.jsonl")).read_text().splitlines()) == 1


def test_completion_does_not_reuse_a_different_finding_on_the_same_day(draft_command):
    first = draft_command("capture", MARK)
    completed_first = draft_command("complete", first)
    second = draft_command("capture", {**MARK, "occurrence": 2, "resolution": "held"})
    assert draft_command("pending", None, PR) == [second]
    completed_second = draft_command("complete", second)
    assert completed_second["finding_id"] == second["finding_id"]
    assert completed_second["resolution"] == "held"
    assert draft_command("complete", first) == completed_first
    assert draft_command("pending", None, PR) == []


@pytest.mark.parametrize(("action", "data", "diagnostic"), [
    ("pending", None, "pending requires a PR URL"),
    ("capture", [], "expected a JSON object"),
])
def test_invalid_invocation_explains_how_to_correct_input(draft_command, capsys, action, data, diagnostic):
    with pytest.raises(SystemExit) as error:
        draft_command(action, data)
    assert error.value.code == 1
    output = capsys.readouterr()
    assert re.search(r"\b" + re.escape(diagnostic) + r"\b", output.err)
    assert output.out == ""


def test_pending_receipts_are_discovered_on_case_sensitive_filesystems(
    tmp_path, draft_command, monkeypatch,
):
    captured = draft_command("capture", MARK)
    real_glob = Path.glob

    def case_sensitive_glob(folder, *args, **kwargs):
        if folder.parent == tmp_path and folder.name not in {entry.name for entry in tmp_path.iterdir()}:
            return iter(())
        return real_glob(folder, *args, **kwargs)

    monkeypatch.setattr(Path, "glob", case_sensitive_glob)
    assert draft_command("pending", None, PR) == [captured]
