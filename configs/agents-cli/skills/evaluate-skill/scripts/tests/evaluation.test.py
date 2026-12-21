import importlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(SKILL_DIR))
    return importlib.import_module("scripts.run_eval")


@pytest.mark.parametrize("profile", [None, "{}", '{"sandbox":{"enabled":true}}'])
def test_should_refuse_to_launch_without_strict_settings(monkeypatch, tmp_path, runner, profile):
    path = tmp_path / "settings.json"
    if profile:
        path.write_text(profile)
    monkeypatch.setattr("scripts.utils.STRICT_SETTINGS", path)
    monkeypatch.setattr(runner.subprocess, "run", lambda *_a, **_k: pytest.fail("unsafe launch"))
    with pytest.raises((OSError, ValueError)):
        runner.run_single_query("query", "demo", "description", 2)


@pytest.mark.parametrize("result", ["success", "error", "incomplete", "exit"])
def test_should_only_score_completed_negative_queries(monkeypatch, tmp_path, runner, result):
    launches = []
    event = {"type": "result", "subtype": "success", "is_error": result == "error"}
    if result == "incomplete":
        event = {"type": "system"}
    def launch(cmd, **kwargs):
        launches.append(cmd)
        return SimpleNamespace(stdout=json.dumps(event), returncode=int(result == "exit"))

    monkeypatch.setattr(runner.subprocess, "run", launch)
    monkeypatch.setattr(runner, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    args = ([{"query": "query", "should_trigger": False}], "demo", "description", 1, 2)
    if result == "success":
        assert runner.run_eval(*args)["summary"]["passed"] == 1
    else:
        with pytest.raises(RuntimeError):
            runner.run_eval(*args)
    cmd, = launches
    assert cmd[cmd.index("--settings") + 1] == str(SKILL_DIR.parents[1] / "sandbox/headless-strict.settings.json")


@pytest.mark.parametrize("exit_code", [0, 1])
def test_should_check_exit_status_when_a_trigger_is_already_buffered(
    monkeypatch, tmp_path, runner, exit_code
):
    def launch(cmd, cwd, **kwargs):
        name = next((Path(cwd) / ".claude/commands").glob("*.md")).stem
        call = {"type": "tool_use", "name": "Skill", "input": {"skill": name}}
        event = {"type": "assistant", "message": {"content": [call]}}
        output = json.dumps(event) + "\n" + json.dumps({"type": "result", "subtype": "success"})
        return SimpleNamespace(stdout=output, returncode=exit_code)

    monkeypatch.setattr(runner.subprocess, "run", launch)
    if exit_code:
        with pytest.raises(RuntimeError):
            runner.run_single_query("query", "demo", "description", 2)
    else:
        assert runner.run_single_query("query", "demo", "description", 2)


def _events(source, tool, args):
    call = {"type": "tool_use", "name": tool, "input": args}
    if source == "assistant":
        return [{"type": "assistant", "message": {"content": [call]}}]
    payload = json.dumps(args)
    blocks = [
        {"type": "content_block_start", "content_block": {**call, "input": {}}},
        *[{"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": part}}
          for part in (payload[:-2], payload[-2:])],
        {"type": "content_block_stop"},
    ]
    return [{"type": "stream_event", "event": block} for block in blocks]


@pytest.mark.parametrize("source", ["assistant", "stream"])
@pytest.mark.parametrize("result", ["error", "exit", "incomplete", "skill", "read", "incidental", "prefix", "other_path"])
def test_should_require_matching_input_and_final_success(monkeypatch, tmp_path, runner, source, result):
    def launch(cmd, cwd, **kwargs):
        path = next((Path(cwd) / ".claude/commands").glob("*.md"))
        tool, args = {
            "read": ("Read", {"file_path": str(path)}),
            "other_path": ("Read", {"file_path": str(tmp_path / path.name)}),
            "incidental": ("Skill", {"skill": "other", "args": path.stem}),
            "prefix": ("Skill", {"skill": path.stem + "-other"}),
        }.get(result, ("Skill", {"skill": path.stem}))
        events = _events(source, tool, args)
        if result != "incomplete":
            events.append({"type": "result", "subtype": "success", "is_error": result == "error"})
        return SimpleNamespace(stdout="\n".join(map(json.dumps, events)), returncode=int(result == "exit"))

    monkeypatch.setattr(runner.subprocess, "run", launch)
    if result in {"error", "exit", "incomplete"}:
        with pytest.raises(RuntimeError):
            runner.run_single_query("query", "demo", "description", 2)
    else:
        assert runner.run_single_query("query", "demo", "description", 2) is (result in {"skill", "read"})


def test_should_keep_timing_tokens_and_actual_run_counts(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SKILL_DIR))
    aggregate = importlib.import_module("scripts.aggregate_benchmark")
    run = tmp_path / "eval-1/with_skill/run-1"
    run.mkdir(parents=True)
    with pytest.raises(ValueError):
        aggregate.generate_benchmark(tmp_path)
    grade = {
        "summary": {"pass_rate": 1, "passed": 1, "failed": 0, "total": 1},
        "execution_metrics": {"output_chars": 999},
        "timing": {"total_duration_seconds": 4},
        "expectations": [{"text": "valid", "passed": True, "evidence": "accepted"}],
    }
    (run / "grading.json").write_text(json.dumps(grade))
    (run / "timing.json").write_text(json.dumps({"total_tokens": 54}))
    report = aggregate.generate_benchmark(tmp_path)
    assert report["metadata"]["runs_per_configuration"] == 1
    assert report["runs"][0]["result"]["tokens"] == 54
    assert report["runs"][0]["result"]["time_seconds"] == 4
    (run / "grading.json").write_text("{}")
    with pytest.raises(ValueError):
        aggregate.generate_benchmark(tmp_path)
