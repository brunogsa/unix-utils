"""Characterization tests for run_loop.py.

run_eval, improve_description, generate_html, webbrowser and the
clock are faked, so no real `claude` binary, no browser and no
real ~/.claude are touched.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]

SKILL_MD = """---
name: demo
description: original description
---
# Demo skill body
"""

PLACEHOLDER_HTML = (
    "<html><body><h1>Starting optimization loop...</h1>"
    "<meta http-equiv='refresh' content='5'></body></html>"
)

LOOP_DEFAULTS = {
    "description_override": None,
    "num_workers": 4,
    "timeout": 30,
    "max_iterations": 3,
    "runs_per_query": 3,
    "trigger_threshold": 0.5,
    "holdout": 0,
    "model": "some-model",
    "verbose": False,
    "live_report_path": None,
    "log_dir": None,
}


def _load_run_loop(monkeypatch):
    monkeypatch.syspath_prepend(str(SKILL_DIR))
    module = importlib.import_module("scripts.run_loop")

    # A fixed clock keeps every printed elapsed time at 0.0s and
    # every timestamped path predictable.
    monkeypatch.setattr(
        module,
        "time",
        SimpleNamespace(time=lambda: 100.0, strftime=lambda fmt: "STAMP"),
    )
    return module


def _make_skill(tmp_path):
    skill_path = tmp_path / "demo-skill"
    skill_path.mkdir()
    (skill_path / "SKILL.md").write_text(SKILL_MD)
    return skill_path


def _query(name, should_trigger):
    return {"query": name, "should_trigger": should_trigger}


def _result(item, passed):
    # A passing positive query triggers on every run, and so
    # does a failing negative one.
    triggers = 3 if item["should_trigger"] == passed else 0
    return {
        "query": item["query"],
        "should_trigger": item["should_trigger"],
        "pass": passed,
        "triggers": triggers,
        "runs": 3,
    }


def _fake_eval(monkeypatch, module, passes):
    """Fake run_eval. passes(description, item) says whether
    the query passes for that description. Records each call's
    kwargs."""
    calls = []

    def fake_run_eval(**kwargs):
        calls.append(kwargs)
        description = kwargs["description"]
        return {
            "results": [
                _result(item, passes(description, item)) for item in kwargs["eval_set"]
            ]
        }

    monkeypatch.setattr(module, "run_eval", fake_run_eval)
    return calls


def _fake_improve(monkeypatch, module, proposals):
    """Fake improve_description. Returns the proposals in
    order and records what each call received."""
    calls = []
    queue = list(proposals)

    def fake_improve_description(request, model, log_dir=None, iteration=None):
        calls.append(
            {
                "request": request,
                "model": model,
                "log_dir": log_dir,
                "iteration": iteration,
            }
        )
        return queue.pop(0)

    monkeypatch.setattr(module, "improve_description", fake_improve_description)
    return calls


def _fake_report(monkeypatch, module):
    """Fake generate_html. Snapshots the data at call time,
    since run_loop keeps appending to the same history list."""
    calls = []

    def fake_generate_html(data, auto_refresh=False, skill_name=""):
        calls.append(
            {
                "data": json.loads(json.dumps(data)),
                "auto_refresh": auto_refresh,
                "skill_name": skill_name,
            }
        )
        return f"HTML(auto_refresh={auto_refresh}, skill={skill_name})"

    monkeypatch.setattr(module, "generate_html", fake_generate_html)
    return calls


def _run_loop(module, eval_set, skill_path, **overrides):
    kwargs = dict(LOOP_DEFAULTS)
    kwargs.update(overrides)
    return module.run_loop(
        eval_set, skill_path, module.LoopConfig(**kwargs)
    )


def _always(passed):
    return lambda description, item: passed


# --- split_eval_set ---


def test_should_reject_an_empty_training_set_before_running_queries(monkeypatch, tmp_path):
    module = _load_run_loop(monkeypatch)
    calls = _fake_eval(monkeypatch, module, _always(True))
    queries = [_query("positive", True), _query("negative", False)]

    with pytest.raises(ValueError, match="training"):
        _run_loop(module, queries, _make_skill(tmp_path), holdout=0.4)

    assert not calls


def test_should_split_the_eval_set_by_should_trigger_with_at_least_one_test_query_per_group(
    monkeypatch,
):
    module = _load_run_loop(monkeypatch)
    positives = [_query(f"pos{i}", True) for i in range(5)]
    negatives = [_query(f"neg{i}", False) for i in range(5)]

    train, test = module.split_eval_set(positives + negatives, 0.4)

    assert len(train) == 6
    assert len(test) == 4
    assert sum(1 for q in test if q["should_trigger"]) == 2
    assert sorted(q["query"] for q in train + test) == sorted(
        q["query"] for q in positives + negatives
    )
    assert module.split_eval_set(positives + negatives, 0.4) == (train, test)


def test_should_hold_out_one_query_per_group_even_when_the_fraction_rounds_to_zero(
    monkeypatch,
):
    module = _load_run_loop(monkeypatch)
    eval_set = [_query("p1", True), _query("p2", True), _query("n1", False), _query("n2", False)]

    train, test = module.split_eval_set(eval_set, 0.1)

    assert len(test) == 2
    assert len(train) == 2


# --- run_loop ---


def test_should_stop_after_the_first_iteration_when_every_train_query_passes(
    monkeypatch, tmp_path
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    eval_set = [_query("pos", True), _query("neg", False)]
    eval_calls = _fake_eval(monkeypatch, module, _always(True))
    improve_calls = _fake_improve(monkeypatch, module, [])

    output = _run_loop(module, eval_set, skill_path)

    results = [_result(eval_set[0], True), _result(eval_set[1], True)]
    assert output == {
        "exit_reason": "all_passed (iteration 1)",
        "original_description": "original description",
        "best_description": "original description",
        "best_score": "2/2",
        "best_train_score": "2/2",
        "best_test_score": None,
        "final_description": "original description",
        "iterations_run": 1,
        "holdout": 0,
        "train_size": 2,
        "test_size": 0,
        "history": [
            {
                "iteration": 1,
                "description": "original description",
                "train_passed": 2,
                "train_failed": 0,
                "train_total": 2,
                "train_results": results,
                "test_passed": None,
                "test_failed": None,
                "test_total": None,
                "test_results": None,
                "passed": 2,
                "failed": 0,
                "total": 2,
                "results": results,
            }
        ],
    }
    assert list(output) == [
        "exit_reason",
        "original_description",
        "best_description",
        "best_score",
        "best_train_score",
        "best_test_score",
        "final_description",
        "iterations_run",
        "holdout",
        "train_size",
        "test_size",
        "history",
    ]
    assert improve_calls == []
    assert eval_calls == [
        {
            "eval_set": eval_set,
            "skill_name": "demo",
            "description": "original description",
            "num_workers": 4,
            "timeout": 30,
            "runs_per_query": 3,
            "trigger_threshold": 0.5,
            "model": "some-model",
        }
    ]


def test_should_start_from_the_description_override_but_report_the_skill_md_description_as_original(
    monkeypatch, tmp_path
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    eval_calls = _fake_eval(monkeypatch, module, _always(True))
    _fake_improve(monkeypatch, module, [])

    output = _run_loop(
        module, [_query("pos", True)], skill_path, description_override="override text"
    )

    assert eval_calls[0]["description"] == "override text"
    assert output["original_description"] == "original description"
    assert output["best_description"] == "override text"
    assert output["history"][0]["description"] == "override text"


def test_should_stop_at_max_iterations_and_improve_once_per_non_final_iteration(
    monkeypatch, tmp_path
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    eval_set = [_query("pos", True), _query("neg", False)]

    # The positive query always fails; the negative passes.
    _fake_eval(monkeypatch, module, lambda description, item: not item["should_trigger"])
    improve_calls = _fake_improve(monkeypatch, module, ["v2"])

    output = _run_loop(module, eval_set, skill_path, max_iterations=2)

    assert output["exit_reason"] == "max_iterations (2)"
    assert output["iterations_run"] == 2
    assert output["final_description"] == "v2"
    assert [h["description"] for h in output["history"]] == ["original description", "v2"]
    assert len(improve_calls) == 1


def test_should_pick_the_iteration_with_the_most_train_passes_and_keep_the_first_on_a_tie(
    monkeypatch, tmp_path
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    eval_set = [_query("q1", True), _query("q2", True), _query("q3", True)]
    passing = {"original description": {"q1"}, "v2": {"q1", "q2"}, "v3": {"q1", "q2"}}
    _fake_eval(
        monkeypatch,
        module,
        lambda description, item: item["query"] in passing[description],
    )
    _fake_improve(monkeypatch, module, ["v2", "v3"])

    output = _run_loop(module, eval_set, skill_path, max_iterations=3)

    assert output["best_description"] == "v2"
    assert output["best_score"] == "2/3"
    assert output["best_train_score"] == "2/3"
    assert output["best_test_score"] is None
    assert output["final_description"] == "v3"


def test_should_split_results_into_train_and_test_and_pick_the_best_iteration_by_test_score(
    monkeypatch, tmp_path
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    positives = [_query(f"pos{i}", True) for i in range(5)]
    negatives = [_query(f"neg{i}", False) for i in range(5)]
    eval_set = positives + negatives
    train_set, test_set = module.split_eval_set(eval_set, 0.4)
    test_names = [q["query"] for q in test_set]
    test_passes = {"original description": 0, "v2": 4, "v3": 2}

    def passes(description, item):
        if item["query"] not in test_names:
            return False
        return test_names.index(item["query"]) < test_passes[description]

    eval_calls = _fake_eval(monkeypatch, module, passes)
    improve_calls = _fake_improve(monkeypatch, module, ["v2", "v3"])
    log_dir = tmp_path / "logs"

    output = _run_loop(
        module, eval_set, skill_path, holdout=0.4, max_iterations=3, log_dir=log_dir
    )

    assert eval_calls[0]["eval_set"] == train_set + test_set
    assert output["exit_reason"] == "max_iterations (3)"
    assert output["iterations_run"] == 3
    assert output["best_description"] == "v2"
    assert output["best_score"] == "4/4"
    assert output["best_train_score"] == "0/6"
    assert output["best_test_score"] == "4/4"
    assert output["final_description"] == "v3"
    assert output["holdout"] == 0.4
    assert output["train_size"] == 6
    assert output["test_size"] == 4
    first = output["history"][0]
    assert (first["train_passed"], first["train_failed"], first["train_total"]) == (0, 6, 6)
    assert (first["test_passed"], first["test_failed"], first["test_total"]) == (0, 4, 4)
    assert sorted(r["query"] for r in first["train_results"]) == sorted(
        q["query"] for q in train_set
    )
    assert sorted(r["query"] for r in first["test_results"]) == sorted(test_names)
    assert first["results"] == first["train_results"]
    assert output["history"][1]["test_passed"] == 4
    assert output["history"][2]["test_passed"] == 2
    assert len(improve_calls) == 2


def test_should_hand_improve_description_the_train_results_with_test_scores_stripped_from_history(
    monkeypatch, tmp_path
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    eval_set = [_query(f"pos{i}", True) for i in range(5)] + [
        _query(f"neg{i}", False) for i in range(5)
    ]

    # Every query fails each iteration, so improve runs twice.
    _fake_eval(monkeypatch, module, _always(False))
    improve_calls = _fake_improve(monkeypatch, module, ["v2", "v3"])
    log_dir = tmp_path / "logs"

    _run_loop(
        module, eval_set, skill_path, holdout=0.4, max_iterations=3, log_dir=log_dir
    )

    assert [(c["model"], c["log_dir"], c["iteration"]) for c in improve_calls] == [
        ("some-model", log_dir, 1),
        ("some-model", log_dir, 2),
    ]
    first = improve_calls[0]["request"]
    assert first.skill_name == "demo"
    assert first.current_description == "original description"
    assert "# Demo skill body" in first.skill_content
    assert first.test_results is None
    assert first.eval_results["summary"] == {"passed": 0, "failed": 6, "total": 6}
    assert len(first.eval_results["results"]) == 6
    assert len(first.history) == 1
    assert not any(key.startswith("test_") for h in first.history for key in h)
    assert first.history[0]["train_passed"] == 0
    assert first.history[0]["description"] == "original description"
    second = improve_calls[1]["request"]
    assert second.current_description == "v2"
    assert [h["iteration"] for h in second.history] == [1, 2]
    assert not any(key.startswith("test_") for h in second.history for key in h)


def test_should_write_a_live_report_after_every_iteration_when_a_path_is_given(
    monkeypatch, tmp_path
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    report_calls = _fake_report(monkeypatch, module)
    _fake_eval(monkeypatch, module, _always(False))
    _fake_improve(monkeypatch, module, ["v2"])
    report_path = tmp_path / "live.html"

    _run_loop(
        module,
        [_query("pos", True)],
        skill_path,
        max_iterations=2,
        live_report_path=report_path,
    )

    assert [(c["auto_refresh"], c["skill_name"]) for c in report_calls] == [
        (True, "demo"),
        (True, "demo"),
    ]
    first = report_calls[0]["data"]
    assert list(first) == [
        "original_description",
        "best_description",
        "best_score",
        "iterations_run",
        "holdout",
        "train_size",
        "test_size",
        "history",
    ]
    assert first["original_description"] == "original description"
    assert first["best_description"] == "original description"
    assert first["best_score"] == "in progress"
    assert first["iterations_run"] == 1
    assert (first["holdout"], first["train_size"], first["test_size"]) == (0, 1, 0)
    assert len(first["history"]) == 1
    second = report_calls[1]["data"]
    assert second["best_description"] == "v2"
    assert second["iterations_run"] == 2
    assert report_path.read_text() == "HTML(auto_refresh=True, skill=demo)"


def test_should_not_generate_a_report_when_no_live_report_path_is_given(
    monkeypatch, tmp_path
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    report_calls = _fake_report(monkeypatch, module)
    _fake_eval(monkeypatch, module, _always(True))
    _fake_improve(monkeypatch, module, [])

    _run_loop(module, [_query("pos", True)], skill_path)

    assert report_calls == []


def test_should_print_nothing_to_stderr_when_not_verbose(monkeypatch, tmp_path, capsys):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    _fake_eval(monkeypatch, module, _always(False))
    _fake_improve(monkeypatch, module, ["v2"])

    _run_loop(module, [_query("pos", True)], skill_path, max_iterations=2)

    assert capsys.readouterr().err == ""


def test_should_print_the_verbose_progress_and_stats_to_stderr(
    monkeypatch, tmp_path, capsys
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    eval_set = [_query("pos", True), _query("neg", False)]

    # Positive fails, negative passes, on both iterations.
    _fake_eval(monkeypatch, module, lambda description, item: not item["should_trigger"])
    _fake_improve(monkeypatch, module, ["NEW"])

    _run_loop(module, eval_set, skill_path, max_iterations=2, verbose=True)

    rule = "=" * 60
    stats = (
        "Train: 3/6 correct, precision=100% recall=0% accuracy=50% (0.0s)\n"
        "  [FAIL] rate=0/3 expected=True: pos\n"
        "  [PASS] rate=0/3 expected=False: neg\n"
    )
    assert capsys.readouterr().err == (
        f"\n{rule}\nIteration 1/2\nDescription: original description\n{rule}\n"
        + stats
        + "\nImproving description...\n"
        + "Proposed (0.0s): NEW\n"
        + f"\n{rule}\nIteration 2/2\nDescription: NEW\n{rule}\n"
        + stats
        + "\nMax iterations reached (2).\n"
        + "\nExit reason: max_iterations (2)\n"
        + "Best score: 1/2 (iteration 1)\n"
    )


def test_should_print_the_split_line_and_a_test_stats_block_when_holdout_is_set(
    monkeypatch, tmp_path, capsys
):
    module = _load_run_loop(monkeypatch)
    skill_path = _make_skill(tmp_path)
    eval_set = [_query(f"pos{i}", True) for i in range(5)] + [
        _query(f"neg{i}", False) for i in range(5)
    ]
    _fake_eval(monkeypatch, module, _always(True))
    _fake_improve(monkeypatch, module, [])

    _run_loop(module, eval_set, skill_path, holdout=0.4, verbose=True)

    err = capsys.readouterr().err
    assert err.startswith("Split: 6 train, 4 test (holdout=0.4)\n")
    assert "Train: 18/18 correct, precision=100% recall=100% accuracy=100% (0.0s)\n" in err
    assert "Test : 12/12 correct" in err
    assert "\nAll train queries passed on iteration 1!\n" in err
    assert err.endswith("\nExit reason: all_passed (iteration 1)\nBest score: 4/4 (iteration 1)\n")


# --- main ---


def _run_main(module, monkeypatch, tmp_path, *cli_args, eval_set=None, skill=True):
    eval_path = tmp_path / "eval.json"
    eval_path.write_text(json.dumps(eval_set or [_query("pos", True), _query("neg", False)]))
    skill_path = _make_skill(tmp_path) if skill else tmp_path / "no-skill"
    argv = [
        "run_loop.py",
        "--eval-set",
        str(eval_path),
        "--skill-path",
        str(skill_path),
        *cli_args,
    ]
    monkeypatch.setattr(sys, "argv", argv)
    module.main()


def _fake_browser(monkeypatch, module):
    """Replace webbrowser.open; records each path and the file
    content at the moment it was opened."""
    opened = []

    def fake_open(path):
        opened.append((path, Path(path).read_text()))

    monkeypatch.setattr(module, "webbrowser", SimpleNamespace(open=fake_open))
    return opened


def test_should_exit_1_with_an_error_when_the_skill_path_has_no_skill_md(
    monkeypatch, tmp_path, capsys
):
    module = _load_run_loop(monkeypatch)

    with pytest.raises(SystemExit) as exit_info:
        _run_main(module, monkeypatch, tmp_path, "--report", "none", skill=False)

    assert exit_info.value.code == 1
    assert capsys.readouterr().err == f"Error: No SKILL.md found at {tmp_path / 'no-skill'}\n"


def test_should_pass_the_cli_defaults_to_the_eval_and_print_the_result_json(
    monkeypatch, tmp_path, capsys
):
    module = _load_run_loop(monkeypatch)
    eval_calls = _fake_eval(monkeypatch, module, _always(True))
    _fake_improve(monkeypatch, module, [])

    _run_main(module, monkeypatch, tmp_path, "--report", "none", "--holdout", "0")

    assert len(eval_calls) == 1
    call = eval_calls[0]
    assert call["skill_name"] == "demo"
    assert call["description"] == "original description"
    assert call["num_workers"] == 10
    assert call["timeout"] == 30
    assert call["runs_per_query"] == 3
    assert call["trigger_threshold"] == 0.5
    assert call["model"] == "claude-sonnet-5"
    captured = capsys.readouterr()
    printed = json.loads(captured.out)
    assert printed["exit_reason"] == "all_passed (iteration 1)"
    assert printed["holdout"] == 0
    assert captured.out == json.dumps(printed, indent=2) + "\n"
    assert captured.err == ""


def test_should_hold_out_40_percent_by_default(monkeypatch, tmp_path, capsys):
    module = _load_run_loop(monkeypatch)
    eval_set = [_query(f"pos{i}", True) for i in range(5)] + [
        _query(f"neg{i}", False) for i in range(5)
    ]
    _fake_eval(monkeypatch, module, _always(True))
    _fake_improve(monkeypatch, module, [])

    _run_main(module, monkeypatch, tmp_path, "--report", "none", eval_set=eval_set)

    printed = json.loads(capsys.readouterr().out)
    assert (printed["holdout"], printed["train_size"], printed["test_size"]) == (0.4, 6, 4)


def test_should_forward_every_cli_option_to_the_loop(monkeypatch, tmp_path, capsys):
    module = _load_run_loop(monkeypatch)
    eval_calls = _fake_eval(monkeypatch, module, _always(False))
    improve_calls = _fake_improve(monkeypatch, module, ["v2"])

    _run_main(
        module,
        monkeypatch,
        tmp_path,
        "--report",
        "none",
        "--holdout",
        "0",
        "--description",
        "override text",
        "--num-workers",
        "2",
        "--timeout",
        "7",
        "--max-iterations",
        "2",
        "--runs-per-query",
        "4",
        "--trigger-threshold",
        "0.9",
        "--model",
        "other-model",
        "--verbose",
    )

    assert [c["description"] for c in eval_calls] == ["override text", "v2"]
    first = eval_calls[0]
    assert (first["num_workers"], first["timeout"], first["runs_per_query"]) == (2, 7, 4)
    assert (first["trigger_threshold"], first["model"]) == (0.9, "other-model")
    assert [c["model"] for c in improve_calls] == ["other-model"]
    captured = capsys.readouterr()
    assert json.loads(captured.out)["iterations_run"] == 2
    assert "Iteration 1/2" in captured.err


def test_should_open_a_placeholder_report_then_replace_it_with_the_final_report(
    monkeypatch, tmp_path, capsys
):
    module = _load_run_loop(monkeypatch)
    _fake_eval(monkeypatch, module, _always(True))
    _fake_improve(monkeypatch, module, [])
    _fake_report(monkeypatch, module)
    opened = _fake_browser(monkeypatch, module)
    report_path = tmp_path / "out.html"

    _run_main(module, monkeypatch, tmp_path, "--report", str(report_path), "--holdout", "0")

    assert opened == [(str(report_path), PLACEHOLDER_HTML)]
    assert report_path.read_text() == "HTML(auto_refresh=False, skill=demo)"
    assert capsys.readouterr().err == f"\nReport: {report_path}\n"


def test_should_put_the_auto_report_in_the_temp_dir_named_by_skill_dir_and_timestamp(
    monkeypatch, tmp_path, capsys
):
    module = _load_run_loop(monkeypatch)
    temp_dir = tmp_path / "tmp"
    temp_dir.mkdir()
    monkeypatch.setattr(module, "tempfile", SimpleNamespace(gettempdir=lambda: str(temp_dir)))
    _fake_eval(monkeypatch, module, _always(True))
    _fake_improve(monkeypatch, module, [])
    _fake_report(monkeypatch, module)
    opened = _fake_browser(monkeypatch, module)

    _run_main(module, monkeypatch, tmp_path, "--holdout", "0")

    expected = temp_dir / "skill_description_report_demo-skill_STAMP.html"
    assert [path for path, _ in opened] == [str(expected)]
    assert expected.read_text() == "HTML(auto_refresh=False, skill=demo)"
    assert capsys.readouterr().err == f"\nReport: {expected}\n"


def test_should_skip_the_report_and_the_browser_when_report_is_none(
    monkeypatch, tmp_path, capsys
):
    module = _load_run_loop(monkeypatch)
    _fake_eval(monkeypatch, module, _always(True))
    _fake_improve(monkeypatch, module, [])
    report_calls = _fake_report(monkeypatch, module)
    opened = _fake_browser(monkeypatch, module)

    _run_main(module, monkeypatch, tmp_path, "--report", "none", "--holdout", "0")

    assert opened == []
    assert report_calls == []
    assert "Report:" not in capsys.readouterr().err


def test_should_save_results_json_and_report_html_in_a_timestamped_results_dir(
    monkeypatch, tmp_path, capsys
):
    module = _load_run_loop(monkeypatch)
    _fake_eval(monkeypatch, module, _always(True))
    _fake_improve(monkeypatch, module, [])
    _fake_report(monkeypatch, module)
    _fake_browser(monkeypatch, module)
    results_root = tmp_path / "results"
    report_path = tmp_path / "out.html"

    _run_main(
        module,
        monkeypatch,
        tmp_path,
        "--report",
        str(report_path),
        "--results-dir",
        str(results_root),
        "--holdout",
        "0",
    )

    results_dir = results_root / "STAMP"
    captured = capsys.readouterr()
    assert (results_dir / "results.json").read_text() == captured.out.rstrip("\n")
    assert (results_dir / "report.html").read_text() == "HTML(auto_refresh=False, skill=demo)"
    assert captured.err == f"\nReport: {report_path}\nResults saved to: {results_dir}\n"


def test_should_save_only_results_json_when_report_is_none_and_pass_logs_dir_to_the_loop(
    monkeypatch, tmp_path, capsys
):
    module = _load_run_loop(monkeypatch)
    _fake_eval(monkeypatch, module, _always(False))
    improve_calls = _fake_improve(monkeypatch, module, ["v2"])
    results_root = tmp_path / "results"

    _run_main(
        module,
        monkeypatch,
        tmp_path,
        "--report",
        "none",
        "--results-dir",
        str(results_root),
        "--holdout",
        "0",
        "--max-iterations",
        "2",
    )

    results_dir = results_root / "STAMP"
    assert sorted(p.name for p in results_dir.iterdir()) == ["results.json"]
    assert [c["log_dir"] for c in improve_calls] == [results_dir / "logs"]
    assert capsys.readouterr().err == f"Results saved to: {results_dir}\n"
