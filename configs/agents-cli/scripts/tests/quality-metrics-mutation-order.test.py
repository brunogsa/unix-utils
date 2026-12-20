import configparser
import json
import sys
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality_metrics import mutation, mutation_budget, mutation_python, mutation_run
from quality_metrics.declaration import Declaration, Language
from quality_metrics.deadline import DeadlineResult
from quality_metrics.mutation import BatchResult
from quality_metrics.mutation_budget import BaselineDeadlineExceeded, MutationEstimate, is_budget_skip
from quality_metrics.mutation_run import run_mutation
from quality_metrics.tools import ToolError

PYTHON = "permission.py"
LARGE = "a_large.ts"
SMALL = "z_small.ts"
FILES = {LARGE: "ts", SMALL: "ts", PYTHON: "python"}
SOURCE = "export const fee = 1;\nexport function total(n: number) {\n  return n + fee;\n}\n"
MEASURE_PYTHON = mutation_python.measure_python_mutation


def write_sources(root):
    (root / PYTHON).write_text("def permitted(user):\n    return user.active\n")
    for path in (LARGE, SMALL):
        (root / path).write_text(SOURCE)
    return root


@pytest.fixture(scope="module")
def shared_sources(tmp_path_factory):
    return write_sources(tmp_path_factory.mktemp("mutation-sources"))


@pytest.fixture
def phase(shared_sources, monkeypatch):
    return build_phase(shared_sources, monkeypatch)


def build_phase(root, monkeypatch):
    monkeypatch.setattr(mutation_run, "_with_gitignored_files", mutation_run._as_built)
    clock = SimpleNamespace(now=10.0, stop_path=None, fail_path=None)
    time = SimpleNamespace(monotonic=lambda: clock.now)
    for module in (mutation_run, mutation, mutation_budget, mutation_python):
        monkeypatch.setattr(module, "time", time)
    events = []
    costs = {LARGE: 20, SMALL: 1}
    declaration = Declaration(
        languages={"ts": Language(extensions=(".ts",), metrics=("mutation",)),
                   "python": Language(extensions=(".py",), metrics=("mutation",))},
        excluded_paths=(), ignored_extensions=(), per_unit=(),
    )
    setup = SimpleNamespace(declaration=declaration,
                            static_run=SimpleNamespace(tree=lambda: root, repo_dir=root),
                            coverage_run=SimpleNamespace())

    def estimate(tree, path, ranges, deadline):
        events.append(("estimate", path, deadline))
        if costs[path] == "expire":
            clock.now = deadline
            raise BaselineDeadlineExceeded("dry run expired")
        return MutationEstimate(costs[path], 1, "dry run")

    def batch(tree, path, ranges, deadline):
        events.append(("test", path, deadline))
        if path == clock.fail_path:
            raise ToolError("Stryker failed to start")
        if path == clock.stop_path:
            clock.now = deadline
            return None
        clock.now += 2
        return BatchResult(killed=1, survivors=[])

    def python(tree, changed, deadline, budget=None, **options):
        events.extend(("test", path, deadline) for path in changed)
        clock.now += 3
        return {"surviving_mutants": [], "mutants_not_run": [], "mutation_summary": {"killed": 1}}

    monkeypatch.setattr(mutation, "estimate_javascript_file", estimate)
    monkeypatch.setattr(mutation, "measure_javascript_mutation", partial(mutation.measure_javascript_mutation, run_batch=batch))
    monkeypatch.setattr(mutation_python, "measure_python_mutation", python)
    return SimpleNamespace(setup=setup, clock=clock, events=events, costs=costs)


def test_ranked_python_permission_change_runs_before_cheaper_typescript(phase):
    result = run_mutation(phase.setup, dict.fromkeys(FILES, {2}), FILES, 100,
                          order=(PYTHON, SMALL, LARGE), deadline=50)

    assert [path for action, path, _ in phase.events if action == "test"] == [PYTHON, SMALL, LARGE]
    assert result.get("mutation_order") == [PYTHON, SMALL, LARGE]


def test_ignores_ranked_source_files_that_are_no_longer_changed(phase):
    changed = {SMALL: "ts", PYTHON: "python"}

    result = run_mutation(phase.setup, dict.fromkeys(changed, {2}), changed, 100,
                          order=(LARGE, PYTHON, SMALL), deadline=50)

    assert [path for action, path, _ in phase.events if action == "test"] == [PYTHON, SMALL]
    assert result["mutation_order"] == [PYTHON, SMALL]


def test_language_batches_forward_the_failed_mutation_tools_repair_ask(phase):
    phase.clock.fail_path = SMALL
    phase.setup.coverage_run.asks = []

    run_mutation(phase.setup, dict.fromkeys(FILES, {2}), FILES, 100)

    [ask] = phase.setup.coverage_run.asks
    assert (ask["tool"], ask["metric"], ask["failed_paths"]) == ("stryker", "mutation", [SMALL])
    assert ask["choices"] == ["fix now", "defer"]
    assert "Stryker failed to start" in ask["reason"]


def test_oversized_file_leaves_budget_to_try_the_next_ranked_file(phase):
    result = run_mutation(phase.setup, dict.fromkeys(FILES, {2}), FILES, 8,
                          order=(PYTHON, LARGE, SMALL), deadline=18)

    assert [path for action, path, _ in phase.events if action == "test"] == [PYTHON, SMALL]
    assert result.get("mutation_order") == [PYTHON, SMALL]
    assert [(row["file"], row["lines"]) for row in result["mutants_not_run"]] == [(LARGE, "2-2")]
    assert result.get("mutation_incomplete") is True


def test_each_file_forecast_and_dispatch_share_the_absolute_phase_deadline(phase):
    run_mutation(phase.setup, dict.fromkeys(FILES, {2}), FILES, 100,
                 order=(PYTHON, SMALL, LARGE), deadline=50)

    assert phase.events == [("test", PYTHON, 50), ("estimate", SMALL, 50), ("test", SMALL, 50),
                            ("estimate", LARGE, 50), ("test", LARGE, 50)]


def test_expired_deadline_marks_disjoint_unfinished_ranges_once_without_launching_tools(phase):
    result = run_mutation(phase.setup, {LARGE: {1, 3}, SMALL: {2}, PYTHON: {2}}, FILES, 100,
                          order=(PYTHON, LARGE, SMALL), deadline=phase.clock.now)

    assert phase.events == []
    assert sorted((row["file"], row["lines"]) for row in result["mutants_not_run"]) == [
        (LARGE, "1-1"), (LARGE, "3-3"), (PYTHON, "2-2"), (SMALL, "2-2"),
    ]
    assert all(is_budget_skip(row["label"]) for row in result["mutants_not_run"])
    assert result["mutation_summary"]["not_run_ranges"] == 4
    assert result.get("mutation_elapsed_seconds") == 0
    assert result.get("mutation_incomplete") is True


def test_forecast_expiry_preserves_finished_python_result_and_skips_remaining_files(phase):
    phase.costs[LARGE] = "expire"

    result = run_mutation(phase.setup, dict.fromkeys(FILES, {2}), FILES, 100,
                          order=(PYTHON, LARGE, SMALL), deadline=18)

    assert phase.events == [("test", PYTHON, 18), ("estimate", LARGE, 18)]
    assert result["mutation_summary"]["killed"] == 1
    assert sorted(row["file"] for row in result["mutants_not_run"]) == [LARGE, SMALL]
    assert result.get("mutation_elapsed_seconds") == 8


def test_execution_expiry_marks_the_interrupted_and_untouched_files_unmeasured(phase):
    phase.clock.stop_path = LARGE
    phase.costs[LARGE] = 1

    result = run_mutation(phase.setup, dict.fromkeys(FILES, {2}), FILES, 100,
                          order=(PYTHON, LARGE, SMALL), deadline=18)

    assert phase.events == [("test", PYTHON, 18), ("estimate", LARGE, 18), ("test", LARGE, 18)]
    assert result["mutation_summary"]["killed"] == 1
    assert sorted((row["file"], row["lines"]) for row in result["mutants_not_run"]) == [(LARGE, "2-2"), (SMALL, "2-2")]
    assert result.get("mutation_order") == [PYTHON, LARGE]


def test_timeout_preserves_measured_disjoint_ranges_and_marks_every_unfinished_range_once(phase, monkeypatch):
    def batch(tree, path, ranges, deadline):
        if path == LARGE:
            phase.clock.now = deadline
            return None
        assert ranges == [(1, 1), (3, 3)]
        survivors = [{"file": SMALL, "line": line, "status": "survived"} for line in (1, 3)]
        return BatchResult(killed=0, survivors=survivors)

    monkeypatch.setattr(mutation, "measure_javascript_mutation", partial(mutation.measure_javascript_mutation, run_batch=batch))
    phase.costs[LARGE] = 1

    result = run_mutation(phase.setup, {SMALL: {1, 3}, LARGE: {1, 3}, PYTHON: {2}}, FILES, 8,
                          order=(SMALL, LARGE, PYTHON), deadline=18)

    assert [(row["file"], row["line"]) for row in result["surviving_mutants"]] == [(SMALL, 1), (SMALL, 3)]
    assert sorted((row["file"], row["lines"]) for row in result["mutants_not_run"]) == [
        (LARGE, "1-1"), (LARGE, "3-3"), (PYTHON, "2-2"),
    ]
    assert all(is_budget_skip(row["label"]) for row in result["mutants_not_run"])
    assert result["mutation_summary"] == {"killed": 0, "survived": 2, "not_run_ranges": 3}
    assert result["mutation_incomplete"] is True


def build_python_forecast_phase(tmp_path, monkeypatch, tax_root):
    phase = build_phase(write_sources(tmp_path), monkeypatch)
    root = phase.setup.static_run.tree()
    (root / "tests").mkdir()
    (root / tax_root / "tests").mkdir(parents=True, exist_ok=True)
    if tax_root == Path("."):
        (root / "tests/test_pricing.py").write_text("from price import total\nfrom tax import total\n")
    else:
        (root / "tests/test_pricing.py").write_text("from price import total\n")
        (root / tax_root / "tests/test_tax.py").write_text("from tax import total\n")
    tax_path = (tax_root / "tax.py").as_posix()
    for path in ("price.py", tax_path):
        (root / path).write_text("def total(n):\n    return n + 1\n")
    sources_seen = []

    def run(command, deadline, cwd, env):
        args = command[command.index("--") + 1:]
        if args[:2] == ["python", "-c"]:
            config = configparser.ConfigParser()
            config.read(Path(cwd) / "setup.cfg")
            sources_seen.append(sorted((Path(cwd) / path).relative_to(root).as_posix()
                                       for path in config["mutmut"]["source_paths"].split()))
            rows = []
            for pattern in json.loads(args[-1]):
                name = pattern.split(".")[0]
                path = f"{name}.py"
                phase.events.append(("forecast", (Path(cwd) / path).relative_to(root).as_posix(), deadline))
                rows.append({"mutant": f"{name}.x_total__mutmut_1", "test_seconds": 1, "path": path,
                             "diff": f"--- {path}\n+++ {path}\n@@ -2 +2 @@\n-    return n + 1\n+    return n - 1"})
            return DeadlineResult(killed=False, returncode=0, stdout=json.dumps(rows))
        return DeadlineResult(killed=False, returncode=0)

    def read(command, deadline, cwd, env):
        source = Path(command[command.index(str(mutation_python.MUTMUT_READBACK)) + 1]).stem
        rows = [["x_total", "killed", None, f"{source}.x_total__mutmut_1"], ["x_total", None, None]]
        return DeadlineResult(killed=False, returncode=0, stdout="\n".join(map(json.dumps, rows)) + "\n")

    tools = mutation_python.MutmutTools(run=run, read=read, clock=lambda: phase.clock.now)
    monkeypatch.setattr(mutation_python, "measure_python_mutation", partial(MEASURE_PYTHON, tools=tools))
    return phase, sources_seen


def test_adjacent_python_files_reuse_import_root_forecast_configuration_before_javascript(tmp_path, monkeypatch):
    phase, sources_seen = build_python_forecast_phase(tmp_path, monkeypatch, Path("."))
    changed = {"price.py": "python", "tax.py": "python", SMALL: "ts"}

    run_mutation(phase.setup, dict.fromkeys(changed, {2}), changed, 100,
                 order=("price.py", "tax.py", SMALL), deadline=50)

    assert phase.events[0][:2] == ("forecast", "price.py")
    assert [sorted(sources) for sources in sources_seen] == [["price.py", "tax.py"]]


def test_python_files_with_same_import_root_forecast_separately_when_typescript_intervenes(tmp_path, monkeypatch):
    phase, sources_seen = build_python_forecast_phase(tmp_path, monkeypatch, Path("."))
    changed = {"price.py": "python", SMALL: "ts", "tax.py": "python"}

    run_mutation(phase.setup, dict.fromkeys(changed, {2}), changed, 100,
                 order=("price.py", SMALL, "tax.py"), deadline=50)

    assert sources_seen == [["price.py"], ["tax.py"]]
    assert [(action, path) for action, path, _ in phase.events] == [
        ("forecast", "price.py"), ("estimate", SMALL), ("test", SMALL), ("forecast", "tax.py"),
    ]


def test_adjacent_python_files_with_different_import_roots_forecast_separately(tmp_path, monkeypatch):
    phase, sources_seen = build_python_forecast_phase(tmp_path, monkeypatch, Path("billing"))
    changed = {"price.py": "python", "billing/tax.py": "python"}

    run_mutation(phase.setup, dict.fromkeys(changed, {2}), changed, 100,
                 order=("price.py", "billing/tax.py"), deadline=50)

    assert sources_seen == [["price.py"], ["billing/tax.py"]]
    assert [(action, path) for action, path, _ in phase.events] == [
        ("forecast", "price.py"), ("forecast", "billing/tax.py"),
    ]
