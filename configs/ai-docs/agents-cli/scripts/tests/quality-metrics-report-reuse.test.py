import json
import shutil
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_report_support import measured, report
from quality_metrics_support import (
    commit_all, head_of, load_measure_script, make_changed_repo, verdict_section,
)
from quality_metrics.cannot_run import cannot_run_record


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


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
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
    script = load_measure_script()
    actual_measure = script.measure_files
    calls = []
    measurement_times = []
    mutation_calls = []

    def measure(*args, **kwargs):
        calls.append("measurement")
        measurement_times.append(time.monotonic())
        return actual_measure(*args, **kwargs)

    def mutation(*args, order=None, deadline=None, **kwargs):
        mutation_calls.append((order, deadline))
        return {"surviving_mutants": [], "mutants_not_run": []}

    monkeypatch.setattr(script, "measure_files", measure)
    monkeypatch.setattr(script, "run_mutation", mutation)
    monkeypatch.chdir(repo)
    arguments = ["--diff", f"{base}...HEAD", "--declaration", str(declaration)]

    def run(*extra):
        try:
            code = script.main([*arguments, *map(str, extra)])
        except SystemExit as error:
            code = error.code
        output = capsys.readouterr()
        return code, json.loads(output.out) if output.out else None

    return run, calls, repo, base, declaration, measurement_times, mutation_calls


def test_should_return_a_matching_private_report_without_repeating_measurements(cli, tmp_path):
    run, calls, *_ = cli
    original_code, original = run()
    assert original_code == 0
    saved = private_json(tmp_path / "report.json", original)
    code, reused = run("--reuse-report", saved)

    assert (code, reused) == (original_code, original)
    assert calls == ["measurement"]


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
def test_should_measure_fresh_instead_of_using_an_unusable_saved_report(cli, tmp_path, invalid):
    run, calls, repo, *_ = cli
    original_code, original = run()
    assert original_code == 0
    valid = private_json(tmp_path / "valid-report.json", original)
    assert run("--reuse-report", valid) == (original_code, original)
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

    assert code == original_code
    assert refreshed["report_inputs"] == original["report_inputs"]
    assert calls == ["measurement", "measurement"]


def test_should_revalidate_the_gate_decision_even_when_a_report_exists(cli, tmp_path):
    run, calls, repo, base, *_ = cli
    decision = private_json(tmp_path / "decision.json", {
        "base": base, "head": head_of(repo), "trusted": True,
        "risk": "Low", "assessment": "confirmed",
        "checkout": str(repo.resolve()), "scope": "full",
    })
    code, original = run("--mutation", "--gate-decision", decision)
    assert code == 0
    saved = private_json(tmp_path / "report.json", original)
    assert run("--mutation", "--gate-decision", decision, "--reuse-report", saved) == (0, original)
    decision.write_text("{}")

    code, reused = run("--mutation", "--gate-decision", decision, "--reuse-report", saved)

    assert code == 2
    assert reused is None
    assert calls == ["measurement"]


@pytest.mark.parametrize(("field", "replacement"), [
    ("checkout", None),
    ("checkout", "/different-checkout"),
    ("scope", None),
    ("scope", "source-only"),
])
def test_should_refuse_gate_decisions_with_missing_or_mismatched_review_context_before_reuse_or_measurement(
    cli, tmp_path, field, replacement,
):
    run, calls, repo, base, *_ = cli
    decision_data = {
        "base": base, "head": head_of(repo), "trusted": True,
        "risk": "Low", "assessment": "confirmed",
        "checkout": str(repo.resolve()), "scope": "full",
    }
    decision = private_json(tmp_path / "decision.json", decision_data)
    arguments = ["--mutation", "--gate-decision", decision]
    code, original = run(*arguments)
    assert code == 0
    saved = private_json(tmp_path / "report.json", original)
    assert run(*arguments, "--reuse-report", saved) == (0, original)
    if replacement is None:
        del decision_data[field]
    else:
        decision_data[field] = replacement
    private_json(decision, decision_data)

    assert run(*arguments, "--reuse-report", saved) == (2, None)
    assert run(*arguments) == (2, None)
    assert calls == ["measurement"]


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
def test_should_measure_fresh_when_the_mutation_gate_inputs_change(cli, tmp_path, change):
    run, calls, repo, base, _, measurement_times, mutation_calls = cli
    decision_data = {
        "base": base, "head": head_of(repo), "trusted": True,
        "risk": "Medium", "assessment": "confirmed",
        "checkout": str(repo.resolve()), "scope": "full",
    }
    ranking_data = {
        "base": base, "head": head_of(repo), "files": [
            {"file": "cart.py", "reason": "calculates the customer total"},
            {"file": "stock.py", "reason": "updates warehouse inventory"},
        ],
    }
    decision = private_json(tmp_path / "decision.json", decision_data)
    ranking = private_json(tmp_path / "ranking.json", ranking_data)
    arguments = ["--mutation", "--gate-decision", decision, "--mutation-ranking", ranking]
    code, original = run(*arguments, "--mutation-budget", "120")
    assert code == 0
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

    code, refreshed = run(*arguments, "--mutation-budget", budget, "--reuse-report", saved)

    assert code == 0
    assert refreshed["report_inputs"] != original["report_inputs"]
    assert calls == ["measurement", "measurement"]
    if change != "trust":
        assert len(mutation_calls) == 2
        assert mutation_calls[-1][1] <= measurement_times[-1] + float(budget)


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
