"""Which changed JS/TS files the mutation phase hands to
Stryker: only production files with code a mutant can change.

A test or fixture file proves nothing when mutated, and a
type-only file or a barrel of re-exports has no mutant at all,
so neither is run nor listed in any mutation record.
"""

import sys
from functools import partial
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    SCRIPTS_DIR,
    coverage_records_of,
    coverage_run_for,
    git,
    head_of,
    install_global_collector,
    install_repo_tool_that_always_times_out,
    make_repo,
)

sys.path.insert(0, str(SCRIPTS_DIR))

import pytest

from quality_metrics import mutation
from quality_metrics.declaration import Declaration, Language
from quality_metrics.failures import TimeoutPolicy
from quality_metrics.touched import Target
from quality_metrics.mutation import BatchResult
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


@pytest.fixture
def mutation_after_repo_test_run(tmp_path, monkeypatch):
    """Runs the mutation phase on one changed TS source after a
    repo test run that always times out under `policy`; returns
    the files handed to Stryker and the phase's result."""
    def run(policy):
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
        result = run_mutation(setup, {"src/discount.ts": None}, {"src/discount.ts": "ts"})
        return handed_to_stryker, result

    return run


class TestRepoTestRunTimeout:
    def test_runs_no_mutant_and_lists_each_changed_range_as_opted_out_when_the_repo_test_run_timed_out(
        self, mutation_after_repo_test_run
    ):
        handed_to_stryker, result = mutation_after_repo_test_run(HEADROOM_GO_POLICY)

        assert handed_to_stryker == []
        assert result["mutants_not_run"] == [{
            "file": "src/discount.ts",
            "lines": "1-3",
            "label": "not run (opted out: the repo test run timed out at 240s)",
        }]

    def test_flags_the_mutation_run_as_opted_out_when_the_repo_test_run_timed_out(
        self, mutation_after_repo_test_run
    ):
        _, result = mutation_after_repo_test_run(HEADROOM_GO_POLICY)

        assert result["mutation_opted_out"] is True


class TestRepoTestRunNeverStarted:
    def test_lists_each_changed_range_as_opted_out_because_headroom_stayed_no_go(
        self, mutation_after_repo_test_run
    ):
        handed_to_stryker, result = mutation_after_repo_test_run(HEADROOM_NO_GO_POLICY)

        assert handed_to_stryker == []
        assert result["mutants_not_run"] == [{
            "file": "src/discount.ts",
            "lines": "1-3",
            "label": "not run (opted out: the repo test run never started, as machine headroom stayed NO-GO)",
        }]

    def test_flags_the_mutation_run_as_opted_out(self, mutation_after_repo_test_run):
        _, result = mutation_after_repo_test_run(HEADROOM_NO_GO_POLICY)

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
