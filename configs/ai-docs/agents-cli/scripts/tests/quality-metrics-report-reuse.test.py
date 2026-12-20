import json
import shutil
import sys
from contextlib import redirect_stdout
from functools import cache
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import DEFAULT, Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_report_support import measured, report
from quality_metrics_support import (
    commit_all, head_of, load_measure_script, make_changed_repo, verdict_section,
)
from quality_metrics.cannot_run import cannot_run_record
from quality_metrics import mutation_policy, report_reuse


DECLARATION = """\
excluded_paths: []
ignored_extensions: [.md, .json, .yaml]
per_unit: []
languages:
  python:
    extensions: [.py]
    metrics: [mutation]
"""


def private_json(path, data):
    path.write_text(json.dumps(data))
    path.chmod(0o600)
    return path


def make_review(tmp_path):
    repo, base = make_changed_repo(
        tmp_path, {
            "cart.py": "def total(a, b):\n    return a + b\n",
            "stock.py": "def available(a, b):\n    return a - b\n",
        }, {
            "cart.py": "def total(a, b):\n    return a - b\n",
            "stock.py": "def available(a, b):\n    return a + b\n",
        }, "change pricing and inventory",
    )
    declaration = tmp_path / "quality-metrics.yaml"
    declaration.write_text(DECLARATION)
    return repo, base, declaration


def make_cli(review, monkeypatch):
    repo, base, declaration = review
    script = load_measure_script()
    actual_measure = script.measure_files
    calls = []
    report_reads = Mock(wraps=report_reuse.read_private_json)
    mutation_calls = []

    def measure(*args, **kwargs):
        calls.append("measurement")
        return actual_measure(*args, **kwargs)

    def mutation(*args, order=None, deadline=None, **kwargs):
        mutation_calls.append((order, deadline))
        return {"surviving_mutants": [], "mutants_not_run": []}

    monkeypatch.setattr(script, "measure_files", measure)
    monkeypatch.setattr(script, "run_mutation", mutation)
    monkeypatch.setattr(report_reuse, "read_private_json", report_reads)
    monkeypatch.chdir(repo)
    arguments = ["--diff", f"{base}...HEAD", "--declaration", str(declaration)]

    def run(*extra):
        output = StringIO()
        with redirect_stdout(output):
            try:
                code = script.main([*arguments, *map(str, extra)])
            except SystemExit as error:
                code = error.code
        return code, json.loads(output.getvalue()) if output.getvalue() else None

    return run, calls, repo, base, declaration, report_reads, mutation_calls


@pytest.fixture
def cli(tmp_path, monkeypatch):
    return make_cli(make_review(tmp_path), monkeypatch)


@pytest.fixture(scope="module")
def shared_review(tmp_path_factory):
    return make_review(tmp_path_factory.mktemp("report-review"))


@pytest.fixture
def shared_cli(shared_review, monkeypatch):
    return make_cli(shared_review, monkeypatch)


def gate_decision_data(repo, base, risk):
    return {
        "base": base, "head": head_of(repo), "trusted": True,
        "risk": risk, "assessment": "confirmed",
        "checkout": str(repo.resolve()), "scope": "full",
    }


def mutation_ranking_data(repo, base):
    return {
        "base": base, "head": head_of(repo), "files": [
            {"file": "cart.py", "reason": "calculates the customer total"},
            {"file": "stock.py", "reason": "updates warehouse inventory"},
        ],
    }


@pytest.fixture(scope="module")
def baseline_reports(shared_review, tmp_path_factory):
    repo, base, _ = shared_review

    @cache
    def measure(risk=None):
        directory = tmp_path_factory.mktemp("baseline-report")
        arguments = []
        if risk is not None:
            decision = private_json(directory / "decision.json", gate_decision_data(repo, base, risk))
            arguments = ["--mutation", "--gate-decision", decision]
        if risk == "Medium":
            ranking = private_json(directory / "ranking.json", mutation_ranking_data(repo, base))
            arguments.extend(["--mutation-ranking", ranking, "--mutation-budget", "120"])
        with pytest.MonkeyPatch.context() as monkeypatch:
            run, calls, *_, mutation_calls = make_cli(shared_review, monkeypatch)
            code, original = run(*arguments)
        assert code == 0
        assert calls == ["measurement"]
        if risk == "Medium":
            assert len(mutation_calls) == 1
        return json.dumps(original)

    def report_for(risk=None):
        return json.loads(measure(risk))

    return report_for


def test_should_return_a_matching_private_report_after_one_lookup_without_repeating_measurements(cli, tmp_path):
    run, calls, *_, report_reads, _mutation_calls = cli
    original_code, original = run()
    assert original_code == 0
    saved = private_json(tmp_path / "report.json", original)
    code, reused = run("--reuse-report", saved)

    assert (code, reused) == (original_code, original)
    assert calls == ["measurement"]
    assert report_reads.call_count == 1


@pytest.mark.parametrize("change", ["declaration", "revision", "source-only"])
def test_should_repeat_measurements_when_the_review_inputs_change(cli, tmp_path, change):
    run, calls, repo, _, declaration, *_ = cli
    original_code, original = run()
    assert original_code == 0
    saved = private_json(tmp_path / "report.json", original)
    assert run("--reuse-report", saved) == (original_code, original)
    extra = []
    if change == "declaration":
        declaration.write_text(DECLARATION.replace("[.md, .json, .yaml]", "[.md, .json, .yaml, .txt]"))
    elif change == "revision":
        (repo / "cart.py").write_text("def total(a, b):\n    return a * b\n")
        commit_all(repo, "change total again")
    else:
        extra = ["--source-only"]

    code, refreshed = run(*extra, "--reuse-report", saved)

    assert code in (0, 1)
    assert refreshed["report_inputs"] != original["report_inputs"]
    assert calls == ["measurement", "measurement"]


@pytest.mark.parametrize("invalid", ["missing", "malformed", "missing-inputs", "repo", "public", "symlink"])
def test_should_measure_fresh_instead_of_using_an_unusable_saved_report(request, tmp_path, invalid):
    if invalid == "repo":
        run, calls, repo, *_ = request.getfixturevalue("cli")
        original_code, original = run()
        assert original_code == 0
        assert calls == ["measurement"]
        calls.clear()
    else:
        run, calls, repo, *_ = request.getfixturevalue("shared_cli")
        original = request.getfixturevalue("baseline_reports")()
    valid = private_json(tmp_path / "valid-report.json", original)
    assert run("--reuse-report", valid) == (0, original)
    saved = tmp_path / "report.json"
    if invalid == "malformed":
        saved.write_text("{not valid json")
        saved.chmod(0o600)
    elif invalid == "missing-inputs":
        private_json(saved, {key: value for key, value in original.items() if key != "report_inputs"})
    elif invalid == "repo":
        saved = private_json(repo / "report.json", original)
    elif invalid == "public":
        private_json(saved, original).chmod(0o644)
    elif invalid == "symlink":
        saved.symlink_to(private_json(tmp_path / "target.json", original))

    code, refreshed = run("--reuse-report", saved)

    assert code == 0
    assert refreshed["report_inputs"] == original["report_inputs"]
    assert calls == ["measurement"]


def test_should_reject_an_invalid_gate_decision_before_reading_the_saved_report(cli, tmp_path):
    run, calls, repo, base, _, report_reads, _ = cli
    decision = private_json(tmp_path / "decision.json", {
        "base": base, "head": head_of(repo), "trusted": True,
        "risk": "Low", "assessment": "confirmed",
        "checkout": str(repo.resolve()), "scope": "full",
    })
    code, original = run("--mutation", "--gate-decision", decision)
    assert code == 0
    saved = private_json(tmp_path / "report.json", original)
    assert run("--mutation", "--gate-decision", decision, "--reuse-report", saved) == (0, original)
    report_reads.reset_mock()
    decision.write_text("{}")

    code, reused = run("--mutation", "--gate-decision", decision, "--reuse-report", saved)

    assert code == 2
    assert reused is None
    assert calls == ["measurement"]
    report_reads.assert_not_called()


@pytest.mark.parametrize(("field", "replacement"), [
    ("checkout", None),
    ("checkout", "/different-checkout"),
    ("scope", None),
    ("scope", "source-only"),
])
def test_should_refuse_gate_decisions_with_missing_or_mismatched_review_context_before_reuse_or_measurement(
    shared_cli, baseline_reports, tmp_path, field, replacement,
):
    run, calls, repo, base, *_ = shared_cli
    decision_data = gate_decision_data(repo, base, "Low")
    decision = private_json(tmp_path / "decision.json", decision_data)
    arguments = ["--mutation", "--gate-decision", decision]
    original = baseline_reports("Low")
    saved = private_json(tmp_path / "report.json", original)
    assert run(*arguments, "--reuse-report", saved) == (0, original)
    if replacement is None:
        del decision_data[field]
    else:
        decision_data[field] = replacement
    private_json(decision, decision_data)

    assert run(*arguments, "--reuse-report", saved) == (2, None)
    assert run(*arguments) == (2, None)
    assert calls == []


def test_should_measure_fresh_when_another_checkout_has_the_same_reviewed_commits(cli, tmp_path, monkeypatch):
    run, calls, repo, *_ = cli
    code, original = run()
    assert code == 0
    saved = private_json(tmp_path / "report.json", original)
    other_checkout = tmp_path / "other-checkout"
    shutil.copytree(repo, other_checkout)
    assert head_of(other_checkout) == head_of(repo)
    monkeypatch.chdir(other_checkout)

    code, refreshed = run("--reuse-report", saved)

    assert code == 0
    assert calls == ["measurement", "measurement"]
    assert refreshed["report_inputs"]["checkout"] == str(other_checkout.resolve())
    assert original["report_inputs"]["checkout"] == str(repo.resolve())


@pytest.mark.parametrize("change", ["risk", "trust", "ranking-order", "ranking-reason", "budget"])
def test_should_measure_fresh_when_the_mutation_gate_inputs_change(
    shared_cli, baseline_reports, tmp_path, change, monkeypatch,
):
    run, calls, repo, base, _, report_reads, mutation_calls = shared_cli
    decision_data = gate_decision_data(repo, base, "Medium")
    ranking_data = mutation_ranking_data(repo, base)
    decision = private_json(tmp_path / "decision.json", decision_data)
    ranking = private_json(tmp_path / "ranking.json", ranking_data)
    arguments = ["--mutation", "--gate-decision", decision, "--mutation-ranking", ranking]
    original = baseline_reports("Medium")
    saved = private_json(tmp_path / "report.json", original)
    budget = "120"
    assert run(*arguments, "--mutation-budget", budget, "--reuse-report", saved) == (0, original)
    if change == "risk":
        private_json(decision, {**decision_data, "risk": "High"})
    elif change == "trust":
        private_json(decision, {**decision_data, "trusted": False})
        arguments = arguments[:-2]
    elif change == "ranking-order":
        private_json(ranking, {**ranking_data, "files": ranking_data["files"][::-1]})
    elif change == "ranking-reason":
        files = [{"file": "cart.py", "reason": "affects invoice totals"}, ranking_data["files"][1]]
        private_json(ranking, {**ranking_data, "files": files})
    else:
        budget = "60"

    report_reads.reset_mock()
    clock = 1200

    def spend_comparison_time(*args, **kwargs):
        nonlocal clock
        clock += 37
        return DEFAULT

    monkeypatch.setattr(mutation_policy, "time", SimpleNamespace(monotonic=lambda: clock))
    report_reads.side_effect = spend_comparison_time

    code, refreshed = run(*arguments, "--mutation-budget", budget, "--reuse-report", saved)

    assert code == 0
    assert refreshed["report_inputs"] != original["report_inputs"]
    assert calls == ["measurement"]
    assert report_reads.call_count == 1
    if change != "trust":
        assert len(mutation_calls) == 1
        order, deadline = mutation_calls[0]
        expected_order = ("stock.py", "cart.py") if change == "ranking-order" else ("cart.py", "stock.py")
        assert order == expected_order
        assert deadline - clock == float(budget) - 37


def test_should_keep_a_failed_review_failed_when_reusing_its_report(cli, tmp_path):
    run, calls, repo, _, declaration, *_ = cli
    declaration.write_text(DECLARATION.replace("[mutation]", "[parameters]"))
    (repo / "cart.py").write_text("def total(a, b, c, d, e, f):\n    return a + b + c + d + e + f\n")
    commit_all(repo, "add six pricing parameters")
    original_code, original = run("--source-only")
    assert original_code == 1
    saved = private_json(tmp_path / "report.json", original)

    code, reused = run("--source-only", "--reuse-report", saved)

    assert (code, reused) == (1, original)
    assert calls == ["measurement"]


def test_should_measure_fresh_when_a_supplied_coverage_report_changes(cli, tmp_path):
    run, calls, repo, base, *_ = cli
    coverage = tmp_path / "coverage.lcov"
    coverage.write_text("SF:cart.py\nDA:2,1\nend_of_record\n")
    reviewed_sha = head_of(repo)
    arguments = [
        "--source-only", "--coverage-lcov", coverage, ".", "--coverage-commit", reviewed_sha,
        "--diff", f"{base}...{reviewed_sha}",
    ]
    code, original = run(*arguments)
    assert code in (0, 1)
    saved = private_json(tmp_path / "report.json", original)
    assert run(*arguments, "--reuse-report", saved) == (code, original)
    coverage.write_text("SF:cart.py\nDA:2,0\nend_of_record\n")

    code, refreshed = run(*arguments, "--reuse-report", saved)

    assert code in (0, 1)
    assert refreshed["report_inputs"] != original["report_inputs"]
    assert calls == ["measurement", "measurement"]


def test_should_explain_a_policy_skip_in_the_human_verdict():
    reason = "Low risk: mutation skipped by gate policy"
    verdict = report.build_verdict({**measured(), "mutation_skip_reason": reason})

    assert reason in verdict


def test_should_expose_incomplete_mutation_coverage_with_actual_order_and_elapsed_time():
    verdict = report.build_verdict({
        **measured(),
        "mutation_order": ["src/pricing.py", "src/cart.py"],
        "mutation_elapsed_seconds": 17.5,
        "mutation_incomplete": True,
        "mutants_not_run": [{"file": "src/stock.py", "lines": "7-9", "label": "not run (budget)"}],
    })

    assert "incomplete" in verdict.lower()
    assert "17.5" in verdict
    assert verdict.index("src/pricing.py") < verdict.index("src/cart.py")
    assert "src/stock.py" in verdict_section(verdict, "Mutants not run")


def test_should_keep_mutation_tool_errors_out_of_the_survivor_list():
    survivor = {
        "file": "src/cart.py", "line": 7, "scope": "file", "metric": "mutation",
        "value": 1, "limit": 0, "mutator": "ArithmeticOperator",
        "replacement": "a - b", "status": "survived",
    }
    failed = cannot_run_record("src/pricing.py", [(4, 8)], "mutmut failed")
    verdict = report.build_verdict({**measured(), "surviving_mutants": [survivor, failed]})

    survivors = verdict_section(verdict, "Surviving mutants")
    assert "(1)" in survivors.splitlines()[0]
    assert "src/cart.py" in survivors
    assert "src/pricing.py" not in survivors
    assert "src/pricing.py" in verdict
