"""Which changed JS/TS files the mutation phase hands to
Stryker: only production files with code a mutant can change.

A test or fixture file proves nothing when mutated, and a
type-only file or a barrel of re-exports has no mutant at all,
so neither is run nor listed in any mutation record.
"""

import importlib.util
import json
import sys
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    SCRIPTS_DIR,
    coverage_records_of,
    coverage_run_for,
    git,
    head_of,
    install_global_collector,
    install_repo_tool_that_always_times_out,
    make_changed_repo,
    make_repo,
)

sys.path.insert(0, str(SCRIPTS_DIR))

import pytest

from quality_metrics import mutation, mutation_python, mutation_run
from quality_metrics.declaration import Declaration, Language
from quality_metrics.failures import TimeoutPolicy
from quality_metrics.touched import Target
from quality_metrics.mutation import BatchResult
from quality_metrics.mutation_budget import MutationEstimate
from quality_metrics.mutation_run import run_mutation
from quality_metrics.static_run import StaticRun

DISCOUNT_SOURCE = """export function discount(total: number): number {
  return total > 100 ? total - 10 : total;
}
"""

DISCOUNT_SPEC = """import { discount } from '../src/discount';

it('takes ten off a big total', () => {
  expect(discount(150)).toBe(140);
});
"""

CONTRACT_FIXTURE = """export const buildContract = (overrides = {}) => ({
  sku: 'SKU-2027-001',
  quantity: 3,
  ...overrides,
});
"""

TYPE_ONLY_SOURCE = """import type { Contract } from './contract';

export interface SkuLine {
  sku: string;
  quantity: number;
}

export type MergedLines = { lines: SkuLine[]; source: Contract };
"""

BARREL_SOURCE = """export * from './discount';
export { buildLines } from './build-lines';
"""


def fitting_estimate(tree, path, ranges, deadline):
    """An estimate of one second, which fits any budget the
    tests here set."""
    return MutationEstimate(test_seconds=0.5, mutants=2, mutant_source="stryker dry run")


@pytest.fixture
def mutated_paths(tmp_path, monkeypatch):
    """Runs the mutation phase over `files` (repo path to text),
    every one changed in full, and returns the paths Stryker was
    handed plus the phase's result."""
    handed_to_stryker = []

    def record_batch(tree, path, ranges, deadline):
        handed_to_stryker.append(path)
        return BatchResult(killed=1, survivors=[])

    monkeypatch.setattr(
        mutation, "measure_javascript_mutation",
        partial(mutation.measure_javascript_mutation, run_batch=record_batch),
    )
    monkeypatch.setattr(mutation, "estimate_javascript_file", fitting_estimate)

    def run(files):
        git(tmp_path, "init", "--quiet", "--initial-branch=main")
        for repo_path, text in files.items():
            (tmp_path / repo_path).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / repo_path).write_text(text)
        declaration = Declaration(
            languages={"ts": Language(extensions=(".ts",), metrics=("mutation",))},
            excluded_paths=(), ignored_extensions=(), per_unit=(),
        )
        setup = SimpleNamespace(
            declaration=declaration,
            static_run=SimpleNamespace(repo_dir=tmp_path, tree=lambda: tmp_path),
            coverage_run=SimpleNamespace(),
        )
        result = run_mutation(setup, dict.fromkeys(files), dict.fromkeys(files, "ts"))
        return handed_to_stryker, result

    return run


def recorded_files(result):
    return {item["file"] for item in result["surviving_mutants"] + result["mutants_not_run"]}


class TestTestFilesAreNeverMutated:
    def test_hands_a_changed_spec_and_a_fixture_under_a_test_folder_to_no_stryker_batch(self, mutated_paths):
        handed, result = mutated_paths({
            "core/src/discount.ts": DISCOUNT_SOURCE,
            "core/test/discount.spec.ts": DISCOUNT_SPEC,
            "core/test/fixtures/contract.fixtures.ts": CONTRACT_FIXTURE,
        })

        assert handed == ["core/src/discount.ts"]
        assert recorded_files(result) == set()


HEADROOM_GO_POLICY = TimeoutPolicy(headroom_is_go=lambda: True)
HEADROOM_NO_GO_POLICY = TimeoutPolicy(headroom_is_go=lambda: False, wait_for_headroom=lambda budget: (False, 0))


def mutation_after_repo_test_run(tmp_path, monkeypatch, policy, **schedule):
    """Runs the mutation phase on one changed TS source after a
    repo test run that always times out under `policy`; returns
    the files handed to Stryker and the phase's result."""
    handed_to_stryker = []

    def record_stryker_run(tree, changed, deadline):
        handed_to_stryker.extend(changed)
        return {"surviving_mutants": [], "mutants_not_run": [], "mutation_summary": {}}

    monkeypatch.setattr(mutation, "measure_javascript_mutation", record_stryker_run)
    repo = make_repo(tmp_path, {
        "jest.config.js": "module.exports = { collectCoverage: true };\n",
        "src/discount.ts": DISCOUNT_SOURCE,
    })
    install_repo_tool_that_always_times_out(tmp_path, monkeypatch)
    install_global_collector(monkeypatch, [], {})
    coverage_run = coverage_run_for(repo, tmp_path, policy=policy)
    coverage_records_of(
        tmp_path, Target(repo / "src/discount.ts", "ts", None, repo_path="src/discount.ts"),
        coverage_run,
    )
    declaration = Declaration(
        languages={"ts": Language(extensions=(".ts",), metrics=("mutation",))},
        excluded_paths=(), ignored_extensions=(), per_unit=(),
    )
    setup = SimpleNamespace(
        declaration=declaration,
        static_run=SimpleNamespace(tree=lambda: repo),
        coverage_run=coverage_run,
    )
    result = run_mutation(setup, {"src/discount.ts": None}, {"src/discount.ts": "ts"}, **schedule)
    return handed_to_stryker, result


@pytest.fixture(scope="module")
def timed_out_repo_test_run(tmp_path_factory):
    with pytest.MonkeyPatch.context() as monkeypatch:
        return mutation_after_repo_test_run(
            tmp_path_factory.mktemp("timed-out-repo-test-run"), monkeypatch, HEADROOM_GO_POLICY,
        )


@pytest.fixture(scope="module")
def repo_test_run_never_started(tmp_path_factory):
    with pytest.MonkeyPatch.context() as monkeypatch:
        return mutation_after_repo_test_run(
            tmp_path_factory.mktemp("repo-test-run-never-started"), monkeypatch, HEADROOM_NO_GO_POLICY,
        )


class TestRepoTestRunTimeout:
    def test_runs_no_mutant_and_lists_each_changed_range_as_opted_out_when_the_repo_test_run_timed_out(
        self, timed_out_repo_test_run
    ):
        handed_to_stryker, result = timed_out_repo_test_run

        assert handed_to_stryker == []
        assert result["mutants_not_run"] == [{
            "file": "src/discount.ts",
            "lines": "1-3",
            "label": "not run (opted out: the repo test run timed out at 240s)",
        }]

    def test_flags_the_mutation_run_as_opted_out_when_the_repo_test_run_timed_out(
        self, timed_out_repo_test_run
    ):
        _, result = timed_out_repo_test_run

        assert result["mutation_opted_out"] is True

    def test_marks_ranked_mutations_as_opted_out_when_the_repo_test_run_timed_out(
        self, tmp_path, monkeypatch,
    ):
        handed_to_stryker, result = mutation_after_repo_test_run(
            tmp_path, monkeypatch, HEADROOM_GO_POLICY, order=("src/discount.ts",),
        )

        assert handed_to_stryker == []
        assert result["mutation_order"] == []
        assert result["mutation_opted_out"] is True
        assert result["mutants_not_run"] == [{
            "file": "src/discount.ts",
            "lines": "1-3",
            "label": "not run (opted out: the repo test run timed out at 240s)",
        }]


class TestRepoTestRunNeverStarted:
    def test_lists_each_changed_range_as_opted_out_because_headroom_stayed_no_go(
        self, repo_test_run_never_started
    ):
        handed_to_stryker, result = repo_test_run_never_started

        assert handed_to_stryker == []
        assert result["mutants_not_run"] == [{
            "file": "src/discount.ts",
            "lines": "1-3",
            "label": "not run (opted out: the repo test run never started, as machine headroom stayed NO-GO)",
        }]

    def test_flags_the_mutation_run_as_opted_out(self, repo_test_run_never_started):
        _, result = repo_test_run_never_started

        assert result["mutation_opted_out"] is True


class TestCodeFreeFilesAreNeverMutated:
    def test_hands_a_type_only_file_and_a_barrel_to_no_stryker_batch(self, mutated_paths):
        handed, result = mutated_paths({
            "core/src/discount.ts": DISCOUNT_SOURCE,
            "core/src/merge/types.ts": TYPE_ONLY_SOURCE,
            "core/src/merge/index.ts": BARREL_SOURCE,
        })

        assert handed == ["core/src/discount.ts"]
        assert recorded_files(result) == set()


TS_MUTATION_DECLARATION = Declaration(
    languages={"ts": Language(extensions=(".ts",), metrics=("mutation",))},
    excluded_paths=(), ignored_extensions=(), per_unit=(),
)
OPENAPI_BUNDLE = '{"openapi": "3.0.3"}\n'
HEAD_REF_EXPORT, WORKING_FILES_COPY = "head-ref export", "working-files copy"


def _tree_refs(repo, mode):
    """`(base_ref, head_ref)` of a StaticRun building its tree
    in `mode`: a head-ref export, or a working-files copy."""
    head = head_of(repo)
    return (head, head) if mode == HEAD_REF_EXPORT else ("HEAD", None)


@pytest.fixture
def tree_during_mutation(tmp_path, monkeypatch):
    """Runs the mutation phase on a changed `src/discount.ts` of
    a repo holding `files`, in the tree a real StaticRun builds
    in `mode`; `after_commit` edits the repo once its refs are
    taken.

    Returns `(read, tree_after)`: what the Stryker batch could
    read from its tree, as name to text or None, for each of
    `names`, and whether the static tree still holds each one
    once the phase has ended.
    """
    def run(files, names, mode, after_commit=lambda repo: None):
        read = {}

        def read_batch(tree, path, ranges, deadline):
            for name in names:
                is_readable = (tree / name).is_file()
                read[name] = (tree / name).read_text() if is_readable else None
            return BatchResult(killed=1, survivors=[])

        monkeypatch.setattr(
            mutation, "measure_javascript_mutation",
            partial(mutation.measure_javascript_mutation, run_batch=read_batch),
        )
        monkeypatch.setattr(mutation, "estimate_javascript_file", fitting_estimate)
        repo = make_repo(tmp_path, {"src/discount.ts": DISCOUNT_SOURCE, **files})
        base_ref, head_ref = _tree_refs(repo, mode)
        after_commit(repo)
        static_run = StaticRun(repo, base_ref, head_ref, {"src/discount.ts": "ts"})
        setup = SimpleNamespace(
            declaration=TS_MUTATION_DECLARATION, static_run=static_run, coverage_run=SimpleNamespace(),
        )
        try:
            run_mutation(setup, {"src/discount.ts": None}, {"src/discount.ts": "ts"})
            tree_after = {name: (static_run.tree() / name).exists() for name in names}
        finally:
            static_run.close()
        return read, tree_after

    return run


@pytest.mark.parametrize("mode", [HEAD_REF_EXPORT, WORKING_FILES_COPY])
class TestGitignoredFilesOfTheWorkingTree:
    def test_lets_the_tests_read_a_gitignored_build_output_beside_the_changed_code(self, tree_during_mutation, mode):
        read, _ = tree_during_mutation({
            ".gitignore": "src/assets/integrator.json\n",
            "src/assets/README.md": "Built by scripts/copy-jsonspec.sh\n",
            "src/assets/integrator.json": OPENAPI_BUNDLE,
        }, ["src/assets/integrator.json"], mode)

        assert read == {"src/assets/integrator.json": OPENAPI_BUNDLE}

    def test_lets_the_tests_read_a_gitignored_file_whose_folder_holds_no_tracked_file(
        self, tree_during_mutation, mode
    ):
        read, _ = tree_during_mutation({
            ".gitignore": "*.generated.json\n",
            "src/generated/openapi.generated.json": OPENAPI_BUNDLE,
        }, ["src/generated/openapi.generated.json"], mode)

        assert read == {"src/generated/openapi.generated.json": OPENAPI_BUNDLE}

    def test_lets_the_tests_read_every_file_of_a_wholly_gitignored_build_folder(self, tree_during_mutation, mode):
        read, _ = tree_during_mutation({
            ".gitignore": "dist\n",
            "dist/index.js": "module.exports = {};\n",
            "dist/types/index.d.ts": "export {};\n",
        }, ["dist/index.js", "dist/types/index.d.ts"], mode)

        assert read == {"dist/index.js": "module.exports = {};\n", "dist/types/index.d.ts": "export {};\n"}

    def test_hides_a_gitignored_type_checker_config_while_showing_a_gitignored_build_output(
        self, tree_during_mutation, mode
    ):
        read, _ = tree_during_mutation({
            ".gitignore": "tsconfig.local.json\nsrc/assets/integrator.json\n",
            "tsconfig.local.json": '{"compilerOptions": {"strict": false}}\n',
            "src/assets/integrator.json": OPENAPI_BUNDLE,
        }, ["tsconfig.local.json", "src/assets/integrator.json"], mode)

        assert read == {"tsconfig.local.json": None, "src/assets/integrator.json": OPENAPI_BUNDLE}

    def test_removes_every_gitignored_file_from_the_tree_once_mutation_ends(self, tree_during_mutation, mode):
        read, tree_after = tree_during_mutation({
            ".gitignore": "src/assets/integrator.json\ndist\n",
            "src/assets/integrator.json": OPENAPI_BUNDLE,
            "dist/index.js": "module.exports = {};\n",
        }, ["src/assets/integrator.json", "dist/index.js"], mode)

        assert read == {"src/assets/integrator.json": OPENAPI_BUNDLE, "dist/index.js": "module.exports = {};\n"}
        assert tree_after == {"src/assets/integrator.json": False, "dist/index.js": False}


def test_keeps_the_head_ref_copy_of_a_file_the_working_tree_now_ignores_beside_a_linked_sibling(
    tree_during_mutation
):
    def ignore_the_committed_bundle(repo):
        git(repo, "rm", "--cached", "--quiet", "src/assets/integrator.json")
        (repo / ".gitignore").write_text("src/assets/*.json\n")
        (repo / "src/assets/integrator.json").write_text('{"openapi": "rebuilt-locally"}\n')
        (repo / "src/assets/schema.json").write_text('{"type": "object"}\n')

    read, _ = tree_during_mutation(
        {"src/assets/integrator.json": OPENAPI_BUNDLE},
        ["src/assets/integrator.json", "src/assets/schema.json"],
        HEAD_REF_EXPORT, after_commit=ignore_the_committed_bundle,
    )

    assert read == {"src/assets/integrator.json": OPENAPI_BUNDLE, "src/assets/schema.json": '{"type": "object"}\n'}


class RecordingMeasure:
    """Stands in for one language's mutation tool: records the
    deadline and options it was handed and returns `estimates`
    as its estimate entries."""

    def __init__(self, estimates=()):
        self.deadline, self.options, self.estimates = None, None, list(estimates)
        self.changed = None
        self.error = ""

    def __call__(self, tree, changed, deadline, **options):
        self.deadline, self.options = deadline, options
        self.changed = changed
        return {
            "surviving_mutants": [], "mutants_not_run": [], "mutation_summary": {},
            "mutation_estimates": self.estimates,
        }


@pytest.fixture
def budgeted_mutation_phase(tmp_path, monkeypatch):
    """Runs the mutation phase on one changed TS source with a
    recording Stryker stand-in; returns the stand-in and the
    phase's result."""
    def run(estimates=(), **budget):
        measure = RecordingMeasure(estimates)
        monkeypatch.setattr(mutation, "measure_javascript_mutation", measure)
        repo = make_repo(tmp_path, {"src/discount.ts": DISCOUNT_SOURCE})
        setup = SimpleNamespace(
            declaration=TS_MUTATION_DECLARATION,
            static_run=SimpleNamespace(repo_dir=repo, tree=lambda: repo),
            coverage_run=SimpleNamespace(),
        )
        result = run_mutation(setup, {"src/discount.ts": None}, {"src/discount.ts": "ts"}, **budget)
        return measure, result

    return run


class TestMutationBudgetOfThePhase:
    def test_passes_the_fraction_of_a_second_remaining_in_the_phase_budget(self, budgeted_mutation_phase, monkeypatch):
        clock = iter([10.0, 10.75])
        monkeypatch.setattr(mutation_run, "time", SimpleNamespace(monotonic=lambda: next(clock)))

        measure, _ = budgeted_mutation_phase(budget_seconds=1)

        assert measure.deadline == 11.0
        assert measure.options["budget"].seconds == 0.25

    def test_hands_stryker_a_deadline_the_caller_set_budget_away(self, budgeted_mutation_phase):
        started = time.monotonic()

        measure, _ = budgeted_mutation_phase(budget_seconds=60)

        assert started + 60 <= measure.deadline <= time.monotonic() + 60

    def test_hands_stryker_the_seconds_left_of_the_caller_set_budget(self, budgeted_mutation_phase):
        measure, _ = budgeted_mutation_phase(budget_seconds=60)

        assert 55 < measure.options["budget"].seconds <= 60

    def test_hands_stryker_the_dry_run_estimator(self, budgeted_mutation_phase):
        measure, _ = budgeted_mutation_phase()

        assert measure.options["budget"].estimate is mutation.estimate_javascript_file

    def test_collects_each_files_estimate_into_the_phase_result(self, budgeted_mutation_phase):
        entry = {"file": "src/discount.ts", "estimate_seconds": 12.0, "ran": True}

        _, result = budgeted_mutation_phase(estimates=[entry])

        assert result["mutation_estimates"] == [entry]


PYTHON_MUTATION_DECLARATION = """\
excluded_paths: []
ignored_extensions: [.md, .json, .yaml, .toml]
per_unit: []
languages:
  python:
    extensions: [.py]
    metrics: [mutation]
"""

CART_MODULE = "def total(items):\n    return sum(items)\n"


@pytest.fixture
def measure_cli():
    spec = importlib.util.spec_from_file_location("measure-quality-metrics", SCRIPTS_DIR / "measure-quality-metrics.py")
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


class DecisionInput(NamedTuple):
    enabled: bool = True
    overrides: dict | None = None
    location: str = "private"
    missing_fields: tuple = ()


class RankingInput(NamedTuple):
    enabled: bool = True
    overrides: dict | None = None


class CheckoutInput(NamedTuple):
    alias_name: str | None = None
    empty: bool = False


def write_decision(decision_path, decision_document, decision, repo):
    for field in decision.missing_fields:
        del decision_document[field]
    decision_path.write_text(json.dumps(decision_document))
    decision_path.chmod(0o600)
    if decision.location == "public":
        decision_path.chmod(0o644)
    elif decision.location == "checkout":
        decision_path = decision_path.rename(repo / "decision.json")
    elif decision.location == "symlink":
        link = decision_path.with_name("decision-link.json")
        link.symlink_to(decision_path)
        decision_path = link
    return decision_path


@pytest.fixture
def source_only_mutation_run(tmp_path, monkeypatch, capsys, measure_cli):
    """Runs the measuring CLI with `arguments` on a committed
    change to cart.py, with a recording mutmut stand-in; returns
    the exit code, the stand-in and the JSON report, or None
    when the run printed none."""
    def run(*arguments, checkout=CheckoutInput(), decision=DecisionInput(), ranking=RankingInput(),
            forecast_calls=None):
        measure = RecordingMeasure()
        files = {"cart.py": CART_MODULE}
        if forecast_calls is None:
            monkeypatch.setattr(mutation_python, "measure_python_mutation", measure)
        else:
            files["pyproject.toml"] = "[tool.mutmut]\nsource_paths = ['cart.py']\n"

            def estimate(tree, path, ranges, deadline, tools):
                forecast_calls.append((path, ranges))
                return MutationEstimate(test_seconds=120, mutants=5, mutant_source="test forecast")

            monkeypatch.setattr(mutation_python, "estimate_python_file", estimate)
        links = ((checkout.alias_name, "cart.py"),) if checkout.alias_name is not None else ()
        repo, base = make_changed_repo(
            tmp_path, files,
            {"README.md": "Cart totals\n"} if checkout.empty else
            {"cart.py": CART_MODULE + "\n\ndef count(items):\n    return len(items)\n"},
            "add count", links=links,
        )
        monkeypatch.chdir(repo)
        declaration = tmp_path / "quality-metrics.yaml"
        declaration.write_text(PYTHON_MUTATION_DECLARATION)
        head = head_of(repo)
        decision_document = {
            "base": base, "head": head, "trusted": True, "risk": "Medium",
            "checkout": str(repo.resolve()), "scope": "source-only" if "--source-only" in arguments else "full",
            "assessment": "confirmed", **(decision.overrides or {}),
        }
        decision_path = write_decision(tmp_path / "decision.json", decision_document, decision, repo)
        ranking_path = tmp_path / "ranking.json"
        ranking_path.write_text(json.dumps({
            "base": base, "head": head,
            "files": [{"file": "cart.py", "reason": "cart totals"}],
            **(ranking.overrides or {}),
        }))
        ranking_path.chmod(0o600)
        gate_arguments = ["--gate-decision", str(decision_path)] if decision.enabled else []
        ranking_arguments = ["--mutation-ranking", str(ranking_path)] if ranking.enabled else []
        try:
            code = measure_cli.main(
                ["--diff", f"{base}...HEAD", *arguments, "--declaration", str(declaration),
                 *gate_arguments, *ranking_arguments]
            )
        except SystemExit as stopped:
            code = stopped.code
        captured = capsys.readouterr()
        measure.error = captured.err
        return code, measure, json.loads(captured.out) if captured.out.strip() else None

    return run


@pytest.fixture
def saved_report_lookup(tmp_path, monkeypatch, measure_cli):
    lookup_calls = []
    saved_report = tmp_path / "saved-report.json"
    saved_report.write_text("{}")
    saved_report.chmod(0o600)

    def lookup(*arguments):
        lookup_calls.append(arguments)

    monkeypatch.setattr(measure_cli, "matching_report", lookup)
    return saved_report, lookup_calls


class TestMutationOnTheCommandLine:
    @pytest.mark.parametrize(("risk", "budget"), [("Medium", 240), ("High", 480)])
    def test_uses_the_risk_specific_deadline(self, source_only_mutation_run, risk, budget):
        start = time.monotonic()
        code, measure, _ = source_only_mutation_run(
            "--source-only", "--mutation", decision=DecisionInput(overrides={"risk": risk}),
        )
        assert code == 0
        assert start + budget <= measure.deadline <= time.monotonic() + budget
        assert budget - (time.monotonic() - start) <= measure.options["budget"].seconds <= budget

    def test_forecasts_changed_source_for_a_confirmed_high_risk_gate(self, source_only_mutation_run):
        forecast_calls = []
        code, _, report = source_only_mutation_run(
            "--source-only", "--mutation", decision=DecisionInput(overrides={"risk": "High"}),
            forecast_calls=forecast_calls,
        )

        assert code == 0
        assert forecast_calls == [("cart.py", [(3, 6)])]
        assert [(entry["file"], entry["estimate_seconds"], entry["ran"])
                for entry in report["mutation_estimates"]] == [("cart.py", 600, False)]

    def test_mutates_changed_source_lines_without_mutating_added_symbolic_links(self, source_only_mutation_run):
        code, measure, _ = source_only_mutation_run(
            "--source-only", "--mutation", checkout=CheckoutInput(alias_name="cart_alias.py"),
        )

        assert code == 0
        assert measure.changed == {"cart.py": [(3, 6)]}

    def test_runs_mutation_on_a_source_only_diff_within_the_mutation_budget(self, source_only_mutation_run):
        _, measure, _ = source_only_mutation_run("--source-only", "--mutation", "--mutation-budget", "60")

        assert measure.options is not None
        assert measure.options["budget"].seconds <= 60

    def test_lists_mutation_as_measured_rather_than_omitted_on_a_source_only_mutation_run(
        self, source_only_mutation_run,
    ):
        _, _, report = source_only_mutation_run("--source-only", "--mutation")

        assert report is not None
        assert "mutation" not in report["omitted_measurements"]

    def test_rejects_a_mutation_budget_without_mutation_as_a_usage_error(self, source_only_mutation_run):
        code, measure, _ = source_only_mutation_run(
            "--mutation-budget", "60", decision=DecisionInput(enabled=False), ranking=RankingInput(enabled=False),
        )

        assert (code, measure.options) == (2, None)

    @pytest.mark.parametrize("decision_options", [
        {"decision": DecisionInput(enabled=False), "ranking": RankingInput(enabled=False)},
        {"decision": DecisionInput(overrides={"trusted": False}), "ranking": RankingInput(enabled=False)},
        {"decision": DecisionInput(overrides={"risk": "Low"}), "ranking": RankingInput(enabled=False)},
    ])
    def test_skips_mutation_outside_a_trusted_medium_or_high_risk_gate(
        self, source_only_mutation_run, decision_options,
    ):
        code, measure, report = source_only_mutation_run("--source-only", "--mutation", **decision_options)

        assert (code, measure.options) == (0, None)
        assert report["mutation_skip_reason"]
        assert "mutation" in report["omitted_measurements"]

    @pytest.mark.parametrize("decision_options", [
        {"decision": DecisionInput(overrides={"assessment": "failed"})},
        {"decision": DecisionInput(overrides={"assessment": "timed-out"})},
        {"decision": DecisionInput(missing_fields=("risk",))},
        {"decision": DecisionInput(overrides={"risk": "Unknown"})},
        {"decision": DecisionInput(overrides={"head": "0" * 40})},
        {"decision": DecisionInput(overrides={"checkout": "/different-checkout"})},
        {"decision": DecisionInput(overrides={"scope": "full"})},
        {"decision": DecisionInput(overrides={"trusted": "true"})},
        {"decision": DecisionInput(location="public")},
        {"decision": DecisionInput(location="checkout")},
        {"decision": DecisionInput(location="symlink")},
        {"ranking": RankingInput(enabled=False)},
        {"ranking": RankingInput(overrides={"base": "0" * 40})},
        {"ranking": RankingInput(overrides={"files": []})},
        {"ranking": RankingInput(overrides={"files": [{"file": "cart.py", "reason": ""}]})},
        {"ranking": RankingInput(overrides={"files": [{"file": "cart.py", "reason": "totals"},
                                                     {"file": "cart.py", "reason": "duplicate"}]})},
        {"ranking": RankingInput(overrides={"files": [{"file": "cart.py", "reason": "cart totals"},
                                                     {"file": "unrelated.py", "reason": "extra"}]})},
    ])
    def test_rejects_invalid_gate_inputs_before_mutation(self, source_only_mutation_run, decision_options):
        code, measure, report = source_only_mutation_run("--source-only", "--mutation", **decision_options)

        assert (code, measure.options, report) == (2, None, None)
        assert "unrecognized arguments" not in measure.error

    @pytest.mark.parametrize("assessment", ["failed", "timed-out"])
    def test_rejects_unconfirmed_high_risk_before_report_lookup_or_forecast(
        self, source_only_mutation_run, saved_report_lookup, assessment,
    ):
        saved_report, lookup_calls = saved_report_lookup
        forecast_calls = []

        code, measure, report = source_only_mutation_run(
            "--source-only", "--mutation", "--reuse-report", str(saved_report),
            decision=DecisionInput(overrides={"risk": "High", "assessment": assessment}),
            forecast_calls=forecast_calls,
        )

        assert (code, report) == (2, None)
        assert "confirmed assessment" in measure.error
        assert lookup_calls == forecast_calls == []

    @pytest.mark.parametrize("budget", ["0", "-1", "nan", "inf", "241"])
    def test_rejects_a_budget_that_is_not_positive_finite_or_within_the_risk_limit(
        self, source_only_mutation_run, budget,
    ):
        code, measure, report = source_only_mutation_run("--source-only", "--mutation", "--mutation-budget", budget)

        assert (code, measure.options, report) == (2, None, None)
        assert "unrecognized arguments" not in measure.error

    def test_lists_exact_changed_mutation_candidates_without_running_tools(self, source_only_mutation_run):
        code, measure, report = source_only_mutation_run(
            "--mutation-candidates", checkout=CheckoutInput(alias_name="cart_alias.py"),
            decision=DecisionInput(enabled=False), ranking=RankingInput(enabled=False),
        )

        assert (code, measure.options) == (0, None)
        assert report.get("candidates") == [{"file": "cart.py", "ranges": [[3, 6]]}]
        assert len(report["base"]) == len(report["head"]) == 40

    def test_empty_eligible_changes_require_no_ranking(self, source_only_mutation_run):
        code, measure, report = source_only_mutation_run(
            "--source-only", "--mutation", checkout=CheckoutInput(empty=True), ranking=RankingInput(enabled=False),
        )

        assert (code, measure.options) == (0, None)
        assert report is not None
        assert "report_inputs" in report
