import json
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    SCRIPTS_DIR, commit_all, git, head_of, install_global_collector, install_stub_tool,
    load_measure_script, make_changed_repo, path_without_tool,
)

sys.path.insert(0, str(SCRIPTS_DIR))

from quality_metrics import mutation, mutation_reuse
from quality_metrics.tool_map import record_deferred_tool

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
STOCK = "warehouse/stock.py"
RANKED = (STOCK, PRICE, TOTAL)
SOURCES = {
    PRICE: "def price(value):\n    return value + 1\n",
    TOTAL: "from price import price\n\ndef total(value):\n    return price(value) * 2\n",
    STOCK: "def stock(value):\n    return value - 1\n",
}
TESTS = {
    "tests/test_price.py": "from price import price\n\ndef test_price():\n    assert price(1) == 2\n",
    "tests/test_total.py": (
        "from pathlib import Path\nfrom total import total\n\ndef test_total():\n"
        "    assert total(1) == int(Path('README.md').read_text())\n"
    ),
    "warehouse/tests/test_stock.py": "from stock import stock\n\ndef test_stock():\n    assert stock(4) > 0\n",
}

MUTMUT = """#!/bin/sh
case "$*" in
  *mutmut_forecast.py*)
    grep 'test_.*py' setup.cfg >> "$FIXTURES/selection"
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
    while [ "$#" -gt 0 ]; do
      case "$1" in *mutmut_readback.py) shift; break ;; esac
      shift
    done
    if [ "$1" = "--run" ]; then
      echo "$2" >> "$FIXTURES/executions"
      shift 2
    fi
    path="$1"
    if [ "$path" = "stock.py" ]; then path="warehouse/stock.py"; fi
    if [ "$path" = "$INCOMPLETE" ]; then exit 0; fi
    cat "$FIXTURES/$1.results"
    ;;
  *"mutmut run "*)
    while [ "$1" != "mutmut" ]; do shift; done
    shift 2
    printf '%s\\n' "$@" >> "$FIXTURES/executions"
    ;;
  *) exit 1 ;;
esac
"""

LIZARD = """#!/bin/sh
for path in "$@"; do
  case "$path" in
    *.py)
      name=$(basename "$path" .py)
      echo "$path" >> "$FIXTURES/measured-functions"
      echo "2,1,5,1,2,$path,location,$name,$name(value),1,4,0,0,0"
      ;;
  esac
done
"""


def prepare_mutants(folder):
    for source in RANKED:
        path = Path(source).name
        name = Path(path).stem
        variant = f"{name}.x_{name}__mutmut_1"
        diff = f"--- {path}\n+++ {path}\n@@ -2 +2 @@\n-    return value\n+    return 0\n"
        forecast = {"mutant": variant, "test_seconds": 1, "path": path, "diff": diff}
        (folder / f"{name}.forecast").write_text(json.dumps(forecast))
        status = "survived" if source == STOCK else "killed"
        rows = [[f"x_{name}", status, diff, variant], [f"x_{name}", None, None]]
        (folder / f"{path}.results").write_text("\n".join(map(json.dumps, rows)) + "\n")


def private_json(path, data):
    path.write_text(json.dumps(data))
    path.chmod(0o600)
    return str(path)


def executed_mutations(log):
    paths = {Path(path).stem: path for path in RANKED}
    runs = []
    for command in log.read_text().splitlines():
        selectors = json.loads(command) if command.startswith("[") else [command]
        for selector in selectors:
            runs.append(paths[selector.partition(".x_")[0]])
    return runs


@pytest.fixture
def review(tmp_path, monkeypatch):
    repo, base = make_changed_repo(
        tmp_path, {"quality-metrics.yaml": DECLARATION, "README.md": "4\n", **TESTS}, SOURCES, "add pricing and stock",
    )
    monkeypatch.chdir(repo)
    prepare_mutants(tmp_path)
    monkeypatch.setenv("FIXTURES", str(tmp_path))
    install_stub_tool(tmp_path, monkeypatch, "uv", MUTMUT)
    install_stub_tool(tmp_path, monkeypatch, "lizard", LIZARD)
    coverage = []
    hits = {PRICE: {1: 1, 2: 1}, TOTAL: {1: 1, 3: 1, 4: 1}, STOCK: {1: 1, 2: 1}}
    install_global_collector(monkeypatch, coverage, hits)
    executions = tmp_path / "executions"
    functions = tmp_path / "measured-functions"

    def measure(*extra, budget=120):
        coverage.clear()
        executions.write_text("")
        functions.write_text("")
        code, report = measure_gate(tmp_path, repo, base, RANKED, "--mutation-budget", str(budget), *extra)
        measured = [Path(source) for source in functions.read_text().splitlines()]
        measured_sources = {path for path in RANKED if any(source.match(path) for source in measured)}
        return code, report, executed_mutations(executions), len(coverage), measured_sources

    return repo, measure


def measure_gate(tmp_path, repo, base, ranked, *extra):
    refs = {"base": base, "head": head_of(repo)}
    decision = private_json(tmp_path / "decision.json", {
        **refs, "checkout": str(repo.resolve()), "scope": "full",
        "trusted": True, "risk": "Medium", "assessment": "confirmed",
    })
    ranking = private_json(tmp_path / "ranking.json", {
        **refs, "files": [{"file": path, "reason": "inventory and pricing"} for path in ranked],
    })
    output = StringIO()
    with redirect_stdout(output):
        code = load_measure_script().main([
            "--diff", f"{base}...HEAD", "--declaration", str(repo / "quality-metrics.yaml"),
            "--mutation", "--gate-decision", decision, "--mutation-ranking", ranking, *extra,
        ])
    assert code in (0, 1), output.getvalue()
    return code, json.loads(output.getvalue())


def same_tree_repair(repo):
    git(repo, "commit", "--allow-empty", "-m", "retry review with identical inputs")


def compare_repair(review, tmp_path, change=None, *, budget=120, incomplete=False):
    repo, measure = review
    original_head = head_of(repo)
    _, original, first_runs, first_collections, first_functions = measure()
    assert first_functions == set(RANKED)
    assert first_runs == list(RANKED)
    assert first_collections == 1
    assert original["mutation_incomplete"] is incomplete
    saved = private_json(tmp_path / "previous.json", original)
    if change is None:
        same_tree_repair(repo)
    else:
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
    test = "warehouse/tests/test_stock.py"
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


GO_TEST = """#!/bin/sh
echo ran >> "$GO_CALLS"
echo 1 > "${3#-coverprofile=}"
"""
CONVERTER = """#!/bin/sh
hits=$(cat "${1#-infile=}")
printf 'SF:price.go\\nDA:3,%s\\nend_of_record\\n' "$hits" > "${2#-outfile=}"
"""


@pytest.fixture
def go_review(tmp_path, monkeypatch):
    declaration = DECLARATION.split("languages:")[0] + "languages:\n  go:\n    extensions: [.go]\n    metrics: [coverage]\n"
    repo, base = make_changed_repo(
        tmp_path, {"quality-metrics.yaml": declaration},
        {"price.go": "package price\n\nfunc Price() int { return 1 }\n"}, "add price",
    )
    monkeypatch.chdir(repo)
    calls = tmp_path / "go-calls"
    monkeypatch.setenv("GO_CALLS", str(calls))
    install_stub_tool(tmp_path, monkeypatch, "go", GO_TEST)
    install_stub_tool(tmp_path, monkeypatch, "gcov2lcov", CONVERTER)
    session = "session-4c9e21"

    def measure(*extra):
        _, report = measure_gate(tmp_path, repo, base, [], "--session-id", session, "--map-dir", str(tmp_path), *extra)
        return report

    original = measure()
    assert calls.read_text().splitlines() == ["ran"]
    assert go_coverage(original)["value"] == 100
    previous = private_json(tmp_path / "previous.json", original)
    same_tree_repair(repo)
    return repo, base, session, calls, lambda: measure("--reuse-report", previous)


def go_coverage(report):
    return next(item for item in report["measurements"] if item["metric"] == "coverage" and item["file"] == "price.go")


def test_repair_safety_a_newly_deferred_global_collector_cannot_reuse_prior_passing_coverage(go_review, tmp_path):
    repo, base, session, calls, retry = go_review
    record_deferred_tool(repo.resolve(), base, "gcov2lcov", session, tmp_path)

    report = retry()

    assert calls.read_text().splitlines() == ["ran"]
    assert go_coverage(report).get("pessimistic") is True
    assert go_coverage(report)["value"] == 0
    assert evidence(report, "reused", "coverage") == []


def test_repair_safety_changing_go_repeats_coverage_despite_the_same_gcov2lcov_tool(go_review, tmp_path, monkeypatch):
    _, _, _, calls, retry = go_review
    replacement = tmp_path / "new-go"
    replacement.mkdir()
    install_stub_tool(replacement, monkeypatch, "go", GO_TEST.replace("echo 1", "echo 0"))

    report = retry()

    assert calls.read_text().splitlines() == ["ran", "ran"]
    assert go_coverage(report)["value"] == 0


STRYKER = """#!/bin/sh
echo 'Instrumented 1 source file(s) with 2 mutants'
if grep -q 'dryRunOnly' "$2"; then exit 0; fi
echo ran >> "$STRYKER_CALLS"
if [ -n "$NODE_VERSIONS" ]; then node --version >> "$NODE_VERSIONS"; fi
cp "$OUTCOME" "$(dirname "$2")/report.json"
"""


def write_repo_executable(path, script):
    path.write_text(script, encoding="utf-8")
    path.chmod(0o755)


@pytest.fixture
def stryker_review(tmp_path, monkeypatch):
    declaration = DECLARATION.replace("python:", "js:").replace("[.py]", "[.js]").replace(
        "[parameters, coverage, mutation]", "[mutation]",
    )
    repo, base = make_changed_repo(
        tmp_path, {
            "quality-metrics.yaml": declaration, ".gitignore": "node_modules/\n",
            "price.test.js": "test('price', () => expect(1).toBe(1))\n",
        },
        {"price.js": "export const price = value => value + 1;\n"}, "add price",
    )
    monkeypatch.chdir(repo)
    jest = repo / "node_modules/.bin/jest"
    jest.parent.mkdir(parents=True)
    write_repo_executable(jest, "#!/bin/sh\nexit 0\n")
    install_stub_tool(tmp_path, monkeypatch, "stryker", STRYKER)
    runner = tmp_path / "bin" / "stryker"
    monkeypatch.setattr(mutation, "STRYKER", runner)
    monkeypatch.setattr(mutation_reuse, "STRYKER", runner)
    calls = tmp_path / "batches"
    outcome = tmp_path / "outcome.json"
    monkeypatch.setenv("STRYKER_CALLS", str(calls))
    monkeypatch.setenv("OUTCOME", str(outcome))

    def measure(statuses, *extra):
        mutant = {"location": {"start": {"line": 1}}, "mutatorName": "ArithmeticOperator"}
        rows = [{**mutant, "status": status} for status in statuses]
        files = {"price.js": {"mutants": rows}} if rows else {}
        outcome.write_text(json.dumps({"files": files}))
        _, report = measure_gate(tmp_path, repo, base, ["price.js"], *extra)
        return report

    return repo, measure, calls


@pytest.mark.parametrize("change_runner", [False, True], ids=["unchanged-jest", "replaced-jest"])
def test_completed_stryker_results_are_reused_only_with_the_same_jest_runner(
    stryker_review, tmp_path, monkeypatch, change_runner,
):
    repo, measure, calls = stryker_review
    install_stub_tool(tmp_path, monkeypatch, "node", "#!/bin/sh\necho v22.0.0\n")
    statuses = ["Killed", "Survived"]
    original = measure(statuses)
    assert original["mutation_estimates"][0]["mutants"] == 2
    assert original["mutation_summary"] == {"killed": 1, "survived": 1, "not_run_ranges": 0}
    assert calls.read_text().splitlines() == ["ran"]
    previous = private_json(tmp_path / "previous.json", original)
    same_tree_repair(repo)
    if change_runner:
        jest = repo / "node_modules/.bin/jest"
        jest.unlink()
        write_repo_executable(jest, "#!/bin/bash\nexit 0\n")

    repaired = measure(statuses, "--reuse-report", previous)

    assert calls.read_text().splitlines() == (["ran", "ran"] if change_runner else ["ran"])
    assert repaired["mutation_summary"] == original["mutation_summary"]
    expected = [] if change_runner else [("price.js", original["report_inputs"]["head"])]
    assert evidence(repaired, "reused", "mutation") == expected


@pytest.mark.parametrize(("node_dir", "test_script"), [
    pytest.param("node_modules/.bin", "jest", id="repository-node"),
    pytest.param("node_modules/alternate", "PATH=./node_modules/alternate:./node_modules/.bin:/usr/bin:/bin jest",
                 id="test-script-node"),
    pytest.param(".tools", "PATH=./.tools:./node_modules/.bin:/usr/bin:/bin jest", id="ignored_runtime"),
])
def test_stryker_safety_changing_the_node_runtime_used_by_stryker_reruns_the_batch(
    stryker_review, tmp_path, monkeypatch, node_dir, test_script,
):
    repo, measure, calls = stryker_review
    install_stub_tool(tmp_path, monkeypatch, "node", "#!/bin/sh\necho v20.0.0\n")
    (repo / "package.json").write_text(json.dumps({"scripts": {"test": test_script}}))
    if node_dir == ".tools":
        (repo / ".gitignore").write_text("node_modules/\n.tools/\n")
        write_repo_executable(repo / "node_modules/.bin/node", "#!/bin/sh\necho v20.0.0\n")
    commit_all(repo, "configure Jest")
    versions = tmp_path / "node-versions"
    monkeypatch.setenv("NODE_VERSIONS", str(versions))
    node = repo / node_dir / "node"
    node.parent.mkdir(exist_ok=True)
    write_repo_executable(node, "#!/bin/sh\necho v22.0.0\n")
    original = measure(["Killed", "Killed"])
    assert versions.read_text().splitlines() == ["v22.0.0"]
    assert original["mutation_summary"]["killed"] == 2
    previous = private_json(tmp_path / "previous.json", original)
    same_tree_repair(repo)
    node.unlink()
    write_repo_executable(node, "#!/bin/bash\necho v24.0.0\n")

    repaired = measure(["Killed", "Survived"], "--reuse-report", previous)

    assert calls.read_text().splitlines() == ["ran", "ran"]
    assert versions.read_text().splitlines() == ["v22.0.0", "v24.0.0"]
    assert repaired["mutation_summary"] == {"killed": 1, "survived": 1, "not_run_ranges": 0}
    assert evidence(repaired, "reused", "mutation") == []


@pytest.mark.parametrize("statuses", [
    pytest.param([], id="missing-file"),
    pytest.param(["Killed", "Pending"], id="partially-classified"),
    pytest.param(["Killed"], id="stryker_safety-fewer-results-than-mutants-in-the-dry-run"),
])
def test_repair_safety_a_stryker_estimate_without_classified_results_cannot_supply_reusable_evidence(
    stryker_review, tmp_path, monkeypatch, statuses,
):
    repo, measure, calls = stryker_review
    install_stub_tool(tmp_path, monkeypatch, "node", "#!/bin/sh\necho v22.0.0\n")
    original = measure(statuses)
    assert calls.read_text().splitlines() == ["ran"]
    assert original["mutation_estimates"][0]["mutants"] == 2
    assert original["mutation_estimates"][0]["mutant_source"] == "stryker dry run"
    previous = private_json(tmp_path / "previous.json", original)
    same_tree_repair(repo)

    repaired = measure(["Killed", "Survived"], "--reuse-report", previous)

    assert calls.read_text().splitlines() == ["ran", "ran"]
    assert repaired["mutation_summary"] == {"killed": 1, "survived": 1, "not_run_ranges": 0}
    assert evidence(repaired, "reused", "mutation") == []


def test_repair_safety_an_unidentified_node_runtime_cannot_authorize_reusing_a_completed_stryker_batch(
    stryker_review, tmp_path, monkeypatch,
):
    repo, measure, calls = stryker_review
    monkeypatch.setenv("PATH", path_without_tool("node"))
    original = measure(["Killed", "Killed"])
    assert original["mutation_summary"]["killed"] == 2
    assert calls.read_text().splitlines() == ["ran"]
    previous = private_json(tmp_path / "previous.json", original)
    same_tree_repair(repo)

    repaired = measure(["Killed", "Survived"], "--reuse-report", previous)

    assert calls.read_text().splitlines() == ["ran", "ran"]
    assert repaired["mutation_summary"]["survived"] == 1


def test_a_same_tree_repair_reuses_clean_coverage_without_launching_the_collector_again(review, tmp_path):
    runs, collections, report, previous, _ = compare_repair(review, tmp_path)

    assert collections == 0
    assert runs == []
    assert report["sources"]
    coverage = {item["file"]: item["value"] for item in report["measurements"] if item["metric"] == "coverage"}
    assert coverage == {PRICE: 100, TOTAL: 100, STOCK: 100}
    assert evidence(report, "reused", "coverage") == [(path, previous) for path in sorted(RANKED)]


def test_changing_the_mutation_budget_invalidates_mutation_without_repeating_coverage(review, tmp_path):
    runs, collections, report, previous, _ = compare_repair(review, tmp_path, budget=60)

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

    runs, _, report, previous, _ = compare_repair((repo, retry), tmp_path, incomplete=True)

    assert runs == [STOCK]
    assert evidence(report, "reused", "mutation") == [(PRICE, previous), (TOTAL, previous)]
    assert report["mutation_incomplete"] is False


def test_repair_safety_a_changed_total_test_refreshes_the_price_it_exercises_indirectly(review, tmp_path):
    test = "tests/test_total.py"
    repair = (test, TESTS[test] + "    assert total(2) == 6\n")
    runs, _, report, previous, _ = compare_repair(review, tmp_path, repair)

    assert runs == [PRICE, TOTAL]
    assert evidence(report, "reused", "mutation") == [(STOCK, previous)]


def test_repair_safety_retrying_an_incomplete_target_keeps_the_full_initial_shared_test_selection(
    review, tmp_path, monkeypatch,
):
    repo, measure = review
    monkeypatch.setenv("INCOMPLETE", TOTAL)
    _, first, runs, *_ = measure()
    assert runs == list(RANKED)
    assert [item["file"] for item in first["mutants_not_run"]] == [TOTAL]
    selection = tmp_path / "selection"
    original = set(selection.read_text().split())
    assert original == {"tests/test_price.py", "tests/test_total.py", "tests/test_stock.py"}
    selection.write_text("")
    monkeypatch.delenv("INCOMPLETE")
    same_tree_repair(repo)

    _, repaired, runs, *_ = measure("--reuse-report", private_json(tmp_path / "saved.json", first))

    assert TOTAL in runs and STOCK not in runs
    assert repaired["mutation_incomplete"] is False
    assert set(selection.read_text().split()) == {"tests/test_price.py", "tests/test_total.py"}


def test_repair_safety_markdown_consumed_by_a_test_refreshes_runtime_while_preserving_static_analysis(review, tmp_path):
    repair = ("README.md", " 4\n")
    runs, collections, report, previous, functions = compare_repair(review, tmp_path, repair)

    assert (runs, collections) == (list(RANKED), 1)
    assert functions == set()
    assert evidence(report, "reused", "functions") == [(path, previous) for path in sorted(RANKED)]
