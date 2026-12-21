import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def aggregator(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    return importlib.import_module("scripts.aggregate_benchmark")


def write_grade(directory, *, summary=None, passed=True, timing=None):
    directory.mkdir(parents=True)
    counts = {"passed": 1, "failed": 1, "total": 2, "pass_rate": 0.5}
    grade = {
        "summary": counts | (summary or {}),
        "expectations": [
            {"text": "Has title", "passed": passed, "evidence": "Heading present"},
            {"text": "Has date", "passed": False, "evidence": "Date absent"},
        ],
        "timing": timing or {},
    }
    (directory / "grading.json").write_text(json.dumps(grade))


@pytest.mark.parametrize("summary", [
    {"passed": 2},
    {"failed": 0},
    {"total": 1},
    {"pass_rate": 0.75},
    {"passed": True},
    {"passed": 2, "failed": 0, "pass_rate": 1},
])
def test_should_reject_counts_that_contradict_grades(tmp_path, aggregator, summary):
    write_grade(tmp_path / "eval-1/with_skill/run-1", summary=summary)
    with pytest.raises(ValueError, match="grading.json"):
        aggregator.generate_benchmark(tmp_path)


@pytest.mark.parametrize("passed", ["false", 1, None])
def test_should_require_a_boolean_verdict(tmp_path, aggregator, passed):
    write_grade(tmp_path / "eval-1/with_skill/run-1", passed=passed)
    with pytest.raises(ValueError, match="grading.json"):
        aggregator.generate_benchmark(tmp_path)


def test_should_distinguish_missing_measurements_from_zero(tmp_path, aggregator):
    case = tmp_path / "eval-1"
    write_grade(case / "with_skill/run-1")
    write_grade(case / "with_skill/run-2", timing={"total_duration_seconds": 4, "total_tokens": 0})
    write_grade(case / "without_skill/run-1")
    report = aggregator.generate_benchmark(tmp_path)
    missing = report["runs"][0]["result"]
    assert all(missing[key] is None for key in ("time_seconds", "tokens", "errors", "tool_calls"))
    summary = report["run_summary"]
    assert summary["with_skill"]["time_seconds"]["mean"] == 4
    assert summary["with_skill"]["tokens"]["mean"] == 0
    assert summary["without_skill"]["time_seconds"] is None
    assert summary["delta"] == {"time_seconds": None, "tokens": None, "pass_rate": "+0.00"}
    assert "| Time | 4.0s ± 0.0s | - | - |" in aggregator.generate_markdown(report)
