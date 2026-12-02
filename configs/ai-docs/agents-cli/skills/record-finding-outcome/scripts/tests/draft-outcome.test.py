"""Verify durable draft receipts across separate CLI invocations."""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "draft-outcome.py"
PR = "https://github.com/example/project/pull/12"
MARK = {"pr": PR, "review_id": 12, "comment_id": 42, "reviewed_commit": "123",
        "original_finding": "First version", "feedback_text": "AI? Which caller?",
        "answer": "Checkout calls it.", "resolution": "answered", "evidence": "shop.py:3"}


def invoke(folder, action, data=None, *args):
    result = subprocess.run([sys.executable, SCRIPT, action, *args,
                             "--learning-folder", folder], input=json.dumps(data),
                            text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


def test_repeated_capture_and_completion_keep_one_verified_answer(tmp_path):
    first = invoke(tmp_path, "capture", MARK)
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


def test_recovery_after_queue_append_finishes_receipt_without_a_duplicate(tmp_path):
    captured = invoke(tmp_path, "capture", MARK)
    verified = invoke(tmp_path, "complete", captured)
    receipt_path = next((tmp_path / "draft-feedback").glob("*.json"))
    receipt_path.write_text(json.dumps(captured))
    assert invoke(tmp_path, "complete", captured) == verified
    assert json.loads(receipt_path.read_text()) == verified
    assert len(next(tmp_path.glob("*.jsonl")).read_text().splitlines()) == 1
