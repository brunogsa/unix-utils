import json
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    SCRIPTS_DIR, commit_all, head_of, install_global_collector, install_stub_tool,
    load_measure_script, make_changed_repo,
)

sys.path.insert(0, str(SCRIPTS_DIR))

DECLARATION = """\
excluded_paths: []
ignored_extensions: [.md, .json, .yaml]
per_unit: []
languages:
  python:
    extensions: [.py]
    metrics: [parameters, coverage, mutation]
"""

PRICE = "price.py"
TOTAL = "total.py"
STOCK = "stock.py"
RANKED = (STOCK, PRICE, TOTAL)
SOURCES = {
    PRICE: "def price(value):\n    return value + 1\n",
    TOTAL: "from price import price\n\ndef total(value):\n    return price(value) * 2\n",
    STOCK: "def stock(value):\n    return value - 1\n",
}
TESTS = {
    "tests/test_price.py": "from price import price\n\ndef test_price():\n    assert price(1) == 2\n",
    "tests/test_total.py": "from total import total\n\ndef test_total():\n    assert total(1) == 4\n",
    "tests/test_stock.py": "from stock import stock\n\ndef test_stock():\n    assert stock(4) > 0\n",
}
DOCS = ("README.md", "Pricing and stock\n")

MUTMUT = """#!/bin/sh
case "$*" in
  *mutmut_forecast.py*)
    separator=''
    printf '['
    for name in stock price total; do
      case "$*" in
        *"$name.x_"*)
          printf '%s' "$separator"
          cat "$FIXTURES/$name.forecast"
          separator=','
          ;;
      esac
    done
    printf ']'
    ;;
  *mutmut_readback.py*)
    while [ "$1" != "--run" ] && [ "$#" -gt 0 ]; do shift; done
    [ "$#" -gt 0 ] || exit 1
    echo "$3" >> "$FIXTURES/executions"
    if [ "$3" = "$INCOMPLETE" ]; then exit 0; fi
    cat "$FIXTURES/$3.results"
    ;;
  *) exit 1 ;;
esac
"""

LIZARD = """#!/bin/sh
for path in "$@"; do
  case "$path" in
    *.py)
      name=$(basename "$path" .py)
      echo "$name.py" >> "$FIXTURES/measured-functions"
      echo "2,1,5,1,2,$path,location,$name,$name(value),1,4,0,0,0"
      ;;
  esac
done
"""


def prepare_mutants(folder):
    for path in RANKED:
        name = Path(path).stem
        variant = f"{name}.x_{name}__mutmut_1"
        diff = f"--- {path}\n+++ {path}\n@@ -2 +2 @@\n-    return value\n+    return 0\n"
        forecast = {"mutant": variant, "test_seconds": 1, "path": path, "diff": diff}
        (folder / f"{name}.forecast").write_text(json.dumps(forecast))
        status = "survived" if path == STOCK else "killed"
        rows = [[f"x_{name}", status, diff, variant], [f"x_{name}", None, None]]
        (folder / f"{path}.results").write_text("\n".join(map(json.dumps, rows)) + "\n")


def private_json(path, data):
    path.write_text(json.dumps(data))
    path.chmod(0o600)
    return str(path)


@pytest.fixture
def review(tmp_path, monkeypatch):
    repo, base = make_changed_repo(
        tmp_path, {"quality-metrics.yaml": DECLARATION, **TESTS}, SOURCES, "add pricing and stock",
    )
    monkeypatch.chdir(repo)
    prepare_mutants(tmp_path)
    monkeypatch.setenv("FIXTURES", str(tmp_path))
    install_stub_tool(tmp_path, monkeypatch, "uv", MUTMUT)
    install_stub_tool(tmp_path, monkeypatch, "lizard", LIZARD)
    coverage = []
    hits = {PRICE: {1: 1, 2: 1}, TOTAL: {1: 1, 3: 1, 4: 1}, STOCK: {1: 1, 2: 1}}
    install_global_collector(monkeypatch, coverage, hits)
    script = load_measure_script()
    executions = tmp_path / "executions"
    functions = tmp_path / "measured-functions"

    def measure(*extra, budget=120):
        refs = {"base": base, "head": head_of(repo)}
        decision = private_json(tmp_path / "decision.json", {
            **refs, "checkout": str(repo.resolve()), "scope": "full",
            "trusted": True, "risk": "Medium", "assessment": "confirmed",
        })
        ranking = private_json(tmp_path / "ranking.json", {
            **refs, "files": [{"file": path, "reason": "inventory and pricing"} for path in RANKED],
        })
        coverage.clear()
        executions.write_text("")
        functions.write_text("")
        output = StringIO()
        with redirect_stdout(output):
            code = script.main([
                "--diff", f"{base}...HEAD", "--declaration", str(repo / "quality-metrics.yaml"),
                "--mutation", "--mutation-budget", str(budget), "--gate-decision", decision,
                "--mutation-ranking", ranking, *extra,
            ])
        assert code in (0, 1), output.getvalue()
        measured_sources = set(functions.read_text().splitlines()).intersection(RANKED)
        return code, json.loads(output.getvalue()), executions.read_text().splitlines(), len(coverage), measured_sources

    return repo, measure


def compare_repair(review, tmp_path, change, *, budget=120, incomplete=False):
    repo, measure = review
    original_head = head_of(repo)
    _, original, first_runs, first_collections, first_functions = measure()
    assert first_functions == set(RANKED)
    assert first_runs == list(RANKED)
    assert first_collections == 1
    assert original["mutation_incomplete"] is incomplete
    saved = private_json(tmp_path / "previous.json", original)
    path, contents = change
    (repo / path).write_text(contents)
    commit_all(repo, "repair review findings")
    code, updated, runs, collections, functions = measure("--reuse-report", saved, budget=budget)
    full_code, full, full_runs, full_collections, full_functions = measure(budget=budget)
    assert full_functions == set(RANKED)
    assert full_runs == list(RANKED)
    assert full_collections == 1
    assert code == full_code
    assert updated["report_inputs"] == full["report_inputs"]
    assert updated["report_inputs"]["head"] == head_of(repo)
    assert updated["mutation_order"] == list(RANKED)
    assert updated["mutation_summary"] == {"killed": 2, "survived": 1, "not_run_ranges": 0}
    for key in (
        "measurements", "violations", "holds_commit", "sources", "asks", "surviving_mutants",
        "mutation_order", "mutation_summary", "mutation_incomplete", "mutants_not_run", "debt",
    ):
        assert updated[key] == full[key], key
    return runs, collections, updated, original_head, functions


def evidence(report, action, family):
    rows = report.get("incremental_metrics", {}).get(action, [])
    selected = [row for row in rows if row["family"] == family]
    assert all(row["reason"].strip() for row in selected)
    return sorted((row["file"], row["head"]) for row in selected)


def test_a_repair_reruns_mutation_for_the_edited_file_and_its_dependents_only(review, tmp_path):
    repair = (PRICE, SOURCES[PRICE].replace("value + 1", "1 + value"))
    runs, _, report, previous, _ = compare_repair(review, tmp_path, repair)

    assert runs == [PRICE, TOTAL]
    assert evidence(report, "reused", "mutation") == [(STOCK, previous)]
    assert evidence(report, "recomputed", "mutation") == [(PRICE, head_of(review[0])), (TOTAL, head_of(review[0]))]


def test_a_changed_test_invalidates_mutation_for_its_target_while_preserving_unrelated_evidence(review, tmp_path):
    test = "tests/test_stock.py"
    repair = (test, TESTS[test].replace("stock(4) > 0", "stock(4) == 3"))
    runs, _, report, previous, _ = compare_repair(review, tmp_path, repair)

    assert runs == [STOCK]
    assert evidence(report, "reused", "mutation") == [(PRICE, previous), (TOTAL, previous)]


def test_shared_test_configuration_refreshes_mutation_but_keeps_unrelated_function_measurements(review, tmp_path):
    repair = ("pytest.ini", "[pytest]\naddopts = -q\n")
    runs, _, report, previous, measured_sources = compare_repair(review, tmp_path, repair)

    assert runs == list(RANKED)
    assert measured_sources == set()
    assert evidence(report, "reused", "functions") == [(path, previous) for path in sorted(RANKED)]
    assert evidence(report, "recomputed", "mutation") == [(path, head_of(review[0])) for path in sorted(RANKED)]


def test_a_documentation_repair_reuses_clean_coverage_without_launching_the_collector_again(review, tmp_path):
    runs, collections, report, previous, _ = compare_repair(review, tmp_path, DOCS)

    assert collections == 0
    assert runs == []
    assert report["sources"]
    coverage = {item["file"]: item["value"] for item in report["measurements"] if item["metric"] == "coverage"}
    assert coverage == {PRICE: 100, TOTAL: 100, STOCK: 100}
    assert evidence(report, "reused", "coverage") == [(path, previous) for path in sorted(RANKED)]


def test_changing_the_mutation_budget_invalidates_mutation_without_repeating_coverage(review, tmp_path):
    runs, collections, report, previous, _ = compare_repair(review, tmp_path, DOCS, budget=60)

    assert runs == list(RANKED)
    assert collections == 0
    assert report["report_inputs"]["budget_seconds"] == 60
    assert evidence(report, "reused", "coverage") == [(path, previous) for path in sorted(RANKED)]


def test_incomplete_mutation_evidence_cannot_pass_as_completed_work(review, tmp_path, monkeypatch):
    monkeypatch.setenv("INCOMPLETE", STOCK)
    repo, measure = review

    def retry(*extra, **kwargs):
        result = measure(*extra, **kwargs)
        monkeypatch.delenv("INCOMPLETE", raising=False)
        return result

    runs, _, report, previous, _ = compare_repair((repo, retry), tmp_path, DOCS, incomplete=True)

    assert runs == [STOCK]
    assert evidence(report, "reused", "mutation") == [(PRICE, previous), (TOTAL, previous)]
    assert report["mutation_incomplete"] is False
