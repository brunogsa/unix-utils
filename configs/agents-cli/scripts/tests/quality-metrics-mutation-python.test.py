"""The soft mutation metric for Python changed lines: mutmut's
real results read back as surviving mutants, partial results
kept when the deadline kills the run, and a pessimistic record
plus an ask when mutmut cannot run at all.
"""

import json
import subprocess
import sys
import time
from configparser import ConfigParser
from difflib import unified_diff
from functools import partial
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import SCRIPTS_DIR

sys.path.insert(0, str(SCRIPTS_DIR))

import pytest

from quality_metrics import mutation_budget, mutation_python
from quality_metrics.deadline import DeadlineResult
from quality_metrics.deferred import DEFERRED_LABEL
from quality_metrics.mutation import NOT_RUN_LABEL
from quality_metrics.mutation_budget import (
    ASSUMED_MUTANTS_PER_LINE, NO_TIME_TO_ESTIMATE, MutationBudget, MutationEstimate, RankedMutationBudget,
)
from quality_metrics.mutation_python import (
    MutmutTools,
    estimate_python_file,
    measure_python_mutation,
    run_mutmut_batch,
)
from quality_metrics.mutation_workload import MUTMUT_COMMAND, MUTMUT_READBACK
from quality_metrics.tools import ToolError

PRICE_SOURCE = """def discount(total):
    if total > 100:
        return total - 10
    return total
"""

WEAK_TEST = """from pkg.price import discount


def test_big_total_gets_ten_off():
    assert discount(150) == 140
"""

BROKEN_TEST = """import not_a_real_module


def test_never_collected():
    assert True
"""

TAX_SOURCE = """def tax(total):
    return total * 2
"""

MODULE_SOURCE = """def first(value):
    return value + 1


def second(value):
    return value * 2
"""

MUTMUT_CONFIG = "[mutmut]\nsource_paths=pkg/\npytest_add_cli_args_test_selection=tests/\n"

FIVE_MINUTES = 300


def write_tree(root, sources, test_source):
    """A tiny package `pkg` with one weak pytest test."""
    (root / "pkg").mkdir()
    (root / "tests").mkdir()
    (root / "pkg/__init__.py").write_text("")
    for name, source in sources.items():
        (root / "pkg" / name).write_text(source)
    (root / "tests/test_price.py").write_text(test_source)
    (root / "setup.cfg").write_text(MUTMUT_CONFIG)
    return root


def unconfigured_tree(root, sources, test_source=WEAK_TEST):
    """The same package with no mutmut config anywhere, in a
    directory name mutmut cannot guess the code from."""
    write_tree(root, sources, test_source)
    (root / "setup.cfg").unlink()
    return root


def side_by_side_tree(root):
    (root / "tools/scripts/tests").mkdir(parents=True)
    (root / "tools/scripts/price.py").write_text(PRICE_SOURCE)
    (root / "tools/scripts/tests/test_price.py").write_text(PATH_LOADED_WEAK_TEST)
    return root


def mutmut_source_paths(tree):
    """The `source_paths` mutmut 3.8.1 would read from the
    tree's setup.cfg `[mutmut]` section, split the way it splits
    a list value."""
    parser = ConfigParser()
    parser.read(tree / "setup.cfg")
    if not parser.has_option("mutmut", "source_paths"):
        return None
    return [line for line in parser.get("mutmut", "source_paths").split("\n") if line]


def mutmut_pytest_args(tree):
    """The extra pytest arguments mutmut 3.8.1 would read from
    the tree's setup.cfg `[mutmut]` section, split the way it
    splits a list value."""
    parser = ConfigParser()
    parser.read(tree / "setup.cfg")
    return [line for line in parser.get("mutmut", "pytest_add_cli_args", fallback="").split("\n") if line]


def mutmut_test_selection(tree):
    """The test files mutmut 3.8.1 would hand pytest, read from
    the tree's setup.cfg `[mutmut]` section."""
    parser = ConfigParser()
    parser.read(tree / "setup.cfg")
    selection = parser.get("mutmut", "pytest_add_cli_args_test_selection", fallback="")
    return [line for line in selection.split("\n") if line]


def no_mutmut_read(*args):
    return DeadlineResult(killed=False, returncode=0)


def recording_tools(seen, read=mutmut_source_paths):
    """Tools whose run appends what `read` finds in the tree's
    mutmut config at that moment to `seen`."""

    def run(command, deadline, cwd, env):
        seen.append(read(Path(cwd)))
        return DeadlineResult(killed=False, returncode=0)

    return MutmutTools(run=run, read=no_mutmut_read)


def show_text(name, status, line_before, line_after, context=("def f(x):",)):
    """What `mutmut show` prints for a mutant on the second line
    of its file."""
    return "\n".join([
        f"# {name}: {status}", "--- pkg/mod.py", "+++ pkg/mod.py", "@@ -1,2 +1,2 @@",
        *[f" {line}" for line in context], f"-{line_before}", f"+{line_after}", "",
    ])


@pytest.fixture(scope="module")
def weak_test_batch(tmp_path_factory):
    """One real mutmut run, shared because it takes seconds."""
    tree = write_tree(tmp_path_factory.mktemp("weak"), {"price.py": PRICE_SOURCE}, WEAK_TEST)
    return run_mutmut_batch(str(tree), "pkg/price.py", [(2, 3)], time.monotonic() + FIVE_MINUTES)


def record(path, line, replacement):
    return {
        "file": path, "line": line, "metric": "mutation", "value": 1, "limit": 0,
        "scope": "file", "mutator": "mutmut", "replacement": replacement,
        "status": "survived",
    }


def uncovered_record(path, line):
    """The record for a changed file no test file names."""
    return {
        "file": path, "line": line, "metric": "mutation", "value": 1, "limit": 0,
        "scope": "file", "mutator": "mutmut", "replacement": None,
        "status": "no coverage",
    }


def test_reports_surviving_line_deletions_only_on_changed_source_lines(tmp_path, monkeypatch):
    path = "pkg/mod.py"
    function_source = (
        "def adjust(value):\n"
        "    value += 4\n"
        "    value *= 2\n"
        "    return floor(value)\n"
    )
    tree = write_tree(tmp_path, {"mod.py": "from math import floor\n\n\n" + function_source}, WEAK_TEST)
    rows = []
    for deleted_statement in ("    value += 4\n", "    value *= 2\n"):
        diff = "".join(unified_diff(
            function_source.splitlines(keepends=True),
            function_source.replace(deleted_statement, "").splitlines(keepends=True),
            fromfile=path,
            tofile=path,
        ))
        rows.append(json.dumps(["x_adjust", "survived", diff]))
    readback = DeadlineResult(killed=False, returncode=0, stdout="\n".join(rows))
    tools = MutmutTools(
        run=lambda *args: DeadlineResult(killed=False, returncode=0),
        read=lambda *args: readback,
    )
    monkeypatch.setattr(mutation_python, "time", SimpleNamespace(monotonic=lambda: 0))

    batch = run_mutmut_batch(str(tree), path, [(6, 6)], FIVE_MINUTES, tools)

    assert batch.survivors == [record(path, 6, "")]


def assert_discount_mutation_results(batch, path):
    assert batch.killed == 2
    assert sorted(batch.survivors, key=lambda item: item["replacement"]) == [
        record(path, 2, "if total > 101:"),
        record(path, 2, "if total >= 100:"),
    ]
    assert batch.not_run == []
    assert not batch.is_deadline_hit


class TestRealMutmutRun:
    def test_reports_each_mutant_the_weak_test_lets_survive_on_the_changed_line(self, weak_test_batch):
        survivors = sorted(weak_test_batch.survivors, key=lambda item: item["replacement"])
        assert survivors == [
            record("pkg/price.py", 2, "if total > 101:"),
            record("pkg/price.py", 2, "if total >= 100:"),
        ]

    def test_counts_the_mutants_the_test_catches_as_killed(self, weak_test_batch):
        assert weak_test_batch.killed == 2

    def test_reports_only_changed_line_mutants_in_a_decorated_method_with_a_shared_name(self, tmp_path):
        source = """class Regular:
    def discount(self, total):
        return total + 1


class Member:
    # Eligibility rules for members.
    @staticmethod
    def discount(total):
        if total > 100:
            return total - 10
        return total
"""
        tests = """from pkg.price import Member, Regular


def test_large_total():
    assert Member.discount(150) == 140
    assert Regular().discount(1) == 2
"""
        tree = write_tree(tmp_path, {"price.py": source}, tests)

        batch = run_mutmut_batch(str(tree), "pkg/price.py", [(10, 10)], time.monotonic() + FIVE_MINUTES)

        assert (batch.killed, sorted(batch.survivors, key=lambda item: item["replacement"])) == (
            0, [
                record("pkg/price.py", 10, "if total > 101:"),
                record("pkg/price.py", 10, "if total >= 100:"),
            ],
        )

    def test_runs_only_the_functions_touching_the_changed_lines(self, tmp_path):
        tree = write_tree(tmp_path, {"mod.py": MODULE_SOURCE}, WEAK_TEST)
        commands = []

        def run(command, deadline, cwd, env):
            commands.append(command)
            return DeadlineResult(killed=False, returncode=0)

        tools = MutmutTools(run=run, read=no_mutmut_read)
        run_mutmut_batch(str(tree), "pkg/mod.py", [(2, 2)], time.monotonic() + FIVE_MINUTES, tools)
        assert commands[0][-1:] == ["pkg.mod.x_first__mutmut_*"]

    def test_should_read_real_mutation_outcomes_in_the_same_launch(self, tmp_path, monkeypatch):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        launches = []
        start_process = subprocess.Popen

        def record_launch(command, **kwargs):
            if command[:len(MUTMUT_COMMAND) - 1] == MUTMUT_COMMAND[:-1]:
                launches.append(command)
            return start_process(command, **kwargs)

        monkeypatch.setattr(subprocess, "Popen", record_launch)

        batch = run_mutmut_batch(str(tree), "pkg/price.py", [(2, 3)], time.monotonic() + FIVE_MINUTES)

        assert_discount_mutation_results(batch, "pkg/price.py")
        assert len(launches) == 1, launches

    @pytest.mark.parametrize("side_by_side", [False, True])
    def test_routes_one_unconfigured_source_to_combined_mutation_and_readback(self, tmp_path, side_by_side):
        path = "tools/scripts/price.py" if side_by_side else "pkg/price.py"
        if side_by_side:
            tree = side_by_side_tree(tmp_path)
            import_root = tree / "tools/scripts"
            local_path, selector = "price.py", "price.x_discount__mutmut_*"
        else:
            tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
            import_root = tree
            local_path, selector = path, "pkg.price.x_discount__mutmut_*"
            (tree / "pytest.ini").write_text(XDIST_PYTEST_INI)
        launches = []

        def combined(command, deadline, cwd, env):
            cwd = Path(cwd)
            for relative_path in (local_path, "tests/test_price.py"):
                original = import_root / relative_path
                mirrored = cwd / "mutants" / relative_path
                assert mirrored.read_text() == original.read_text()
                assert not mirrored.samefile(original)
            assert mutmut_pytest_args(cwd) == ["-n", "0"]
            if not side_by_side:
                assert (cwd / "pytest.ini").read_text() == XDIST_PYTEST_INI
            args = command[len(MUTMUT_COMMAND) - 1:]
            launches.append((cwd, mutmut_source_paths(cwd), mutmut_test_selection(cwd), args))
            diff = discount_diff(PRICE_SOURCE.replace("total > 100", "total >= 100"))
            stdout = json.dumps(["x_discount", "survived", diff])
            return DeadlineResult(killed=False, returncode=0, stdout=stdout)

        def unexpected_launch(*args):
            pytest.fail("a single source should use combined mutation and readback")

        tools = MutmutTools(run=unexpected_launch, read=unexpected_launch, combine=combined)
        result = measure_python_mutation(tree, {path: [(2, 3)]}, time.monotonic() + FIVE_MINUTES, tools)

        (cwd, source_paths, test_paths, args), = launches
        assert (cwd, source_paths, test_paths) == (import_root, [local_path], ["tests/test_price.py"])
        assert args[:3] == ["python", str(MUTMUT_READBACK), "--run"]
        assert json.loads(args[3]) == [selector]
        assert args[4] == local_path
        assert json.loads(args[5]) == ["x_discount"]
        assert result["surviving_mutants"] == [record(path, 2, "if total >= 100:")]
        assert result["mutants_not_run"] == result["asks"] == []
        if not side_by_side:
            assert (tree / "pytest.ini").read_text() == XDIST_PYTEST_INI

    # With xdist workers mutmut records no test per mutant, so
    # it stops early and every mutant reads "not checked".
    def test_measures_a_tree_whose_pytest_config_starts_xdist_workers(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        (tree / "pytest.ini").write_text(XDIST_PYTEST_INI)

        with mutation_python._run_only_mutmut_config(tree, ["pkg/price.py"], ["tests/test_price.py"]):
            batch = run_mutmut_batch(str(tree), "pkg/price.py", [(2, 3)], time.monotonic() + FIVE_MINUTES)

        assert_discount_mutation_results(batch, "pkg/price.py")
        assert (tree / "pytest.ini").read_text() == XDIST_PYTEST_INI

    # The layout of a scripts folder whose tests sit in a nested
    # tests/ folder and import the script through a path built
    # from their own location, which mutmut only copies on its
    # own for a top-level tests/ folder.
    def test_measures_a_file_whose_tests_sit_beside_it_and_load_it_from_their_own_location(self, tmp_path):
        tree = side_by_side_tree(tmp_path / "repo")
        scripts = tree / "tools/scripts"
        with mutation_python._run_only_mutmut_config(scripts, ["price.py"], ["tests/test_price.py"]):
            batch = run_mutmut_batch(str(scripts), "price.py", [(2, 3)], time.monotonic() + FIVE_MINUTES)

        assert_discount_mutation_results(batch, "price.py")


PATH_LOADED_WEAK_TEST = """import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from price import discount


def test_big_total_gets_ten_off():
    assert discount(150) == 140
"""
TAX_TEST = """from pkg.tax import tax


def test_doubles_the_total():
    assert tax(2) == 4
"""
UNRELATED_TEST = """def test_shipping_is_free():
    assert True
"""


XDIST_PYTEST_INI = "[pytest]\naddopts = -n 2\n"
FLAKE8_ONLY_SETUP_CFG = "[flake8]\nmax-line-length = 100\n"
OWN_PYPROJECT_CONFIG = '[tool.mutmut]\nsource_paths = ["pkg/"]\n'


class TestRunOnlyMutmutConfig:
    def test_runs_all_admitted_files_in_the_import_root_with_one_command(self, tmp_path):
        checkout = tmp_path / "checkout"
        checkout.mkdir()
        unconfigured_tree(checkout, {"price.py": PRICE_SOURCE, "tax.py": TAX_SOURCE})
        (checkout / "tests/test_tax.py").write_text(TAX_TEST)
        seen = []
        reader = FakePytestRun(stdout="")
        changed = {"checkout/pkg/price.py": [(2, 3)], "checkout/pkg/tax.py": [(2, 2)]}

        def run(command, deadline, cwd, env):
            seen.append((mutmut_source_paths(cwd), command[-2:]))
            return DeadlineResult(killed=False, returncode=0)

        tools = MutmutTools(run=run, read=reader)
        result = measure_python_mutation(tmp_path, changed, time.monotonic() + FIVE_MINUTES, tools)

        assert seen == [
            (["pkg/price.py", "pkg/tax.py"], ["pkg.price.x_discount__mutmut_*", "pkg.tax.x_tax__mutmut_*"]),
        ]
        assert [cwd for _, cwd in reader.calls] == [checkout, checkout]
        assert result["asks"] == []

    def test_runs_only_the_test_files_that_name_the_changed_file(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        (tree / "tests/test_shipping.py").write_text(UNRELATED_TEST)
        seen = []

        measure_python_mutation(
            str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES,
            recording_tools(seen, read=mutmut_test_selection),
        )

        assert seen == [["tests/test_price.py"]]

    def test_scores_a_changed_file_no_test_names_as_uncovered_without_running_mutmut(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE, "tax.py": TAX_SOURCE})
        seen = []

        result = measure_python_mutation(
            str(tree), {"pkg/tax.py": [(2, 2)]}, time.monotonic() + FIVE_MINUTES, recording_tools(seen),
        )

        assert (seen, result["surviving_mutants"], result["asks"]) == (
            [], [uncovered_record("pkg/tax.py", 2)], [],
        )

    def test_skips_uncovered_scoring_for_a_module_assignment_above_an_untouched_function(self, tmp_path):
        tax_source = f"TAX_RATE = 2\n\n\n{TAX_SOURCE}"
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE, "tax.py": tax_source})
        seen = []

        result = measure_python_mutation(
            str(tree), {"pkg/tax.py": [(1, 1)]}, time.monotonic() + FIVE_MINUTES, recording_tools(seen),
        )

        assert (seen, result["surviving_mutants"], result["asks"]) == ([], [], [])

    def test_scores_unreadable_or_invalid_source_as_uncovered_when_no_test_names_it(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE, "tax.py": "TAX_RATE = (\n"})
        seen = []
        changed = {"pkg/tax.py": [(1, 1)], "pkg/missing.py": [(1, 1)]}

        result = measure_python_mutation(str(tree), changed, time.monotonic() + FIVE_MINUTES, recording_tools(seen))

        assert (seen, result["surviving_mutants"], result["asks"]) == (
            [], [uncovered_record("pkg/missing.py", 1), uncovered_record("pkg/tax.py", 1)], [],
        )

    def test_copies_the_folders_of_the_changed_file_and_its_tests_into_the_mutants_tree_keeping_links(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        (tree / "vendored").mkdir()
        (tree / "pkg/vendored").symlink_to(tree / "vendored")
        copied = []

        def run(command, deadline, cwd, env):
            mutants = Path(cwd) / "mutants"
            copied.append([
                (mutants / "pkg/price.py").is_file(),
                (mutants / "tests/test_price.py").is_file(),
                (mutants / "pkg/vendored").is_symlink(),
            ])
            return DeadlineResult(killed=False, returncode=0)

        tools = MutmutTools(run=run, read=no_mutmut_read)
        measure_python_mutation(str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, tools)

        assert copied == [[True, True, True]]

    def test_runs_mutmut_pytest_on_a_single_process_with_no_xdist_workers(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        seen = []

        measure_python_mutation(
            str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES,
            recording_tools(seen, read=mutmut_pytest_args),
        )

        assert seen == [["-n", "0"]]

    def test_leaves_no_setup_cfg_behind_once_mutmut_is_done(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})

        measure_python_mutation(str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, recording_tools([]))

        assert not (tree / "setup.cfg").exists()

    def test_adds_a_mutmut_section_to_a_setup_cfg_without_one_while_mutmut_runs(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        (tree / "setup.cfg").write_text(FLAKE8_ONLY_SETUP_CFG)
        seen = []

        measure_python_mutation(str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, recording_tools(seen))

        assert seen == [["pkg/price.py"]]

    def test_restores_a_setup_cfg_without_a_mutmut_section_byte_for_byte(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        (tree / "setup.cfg").write_text(FLAKE8_ONLY_SETUP_CFG)

        measure_python_mutation(str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, recording_tools([]))

        assert (tree / "setup.cfg").read_text() == FLAKE8_ONLY_SETUP_CFG

    def test_restores_a_setup_cfg_when_mutmut_raises_mid_run(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        (tree / "setup.cfg").write_text(FLAKE8_ONLY_SETUP_CFG)

        def crash(command, deadline, cwd, env):
            raise KeyboardInterrupt

        with pytest.raises(KeyboardInterrupt):
            measure_python_mutation(
                str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, MutmutTools(run=crash),
            )

        assert (tree / "setup.cfg").read_text() == FLAKE8_ONLY_SETUP_CFG

    @pytest.mark.parametrize("own_config_file, own_config", [
        ("setup.cfg", MUTMUT_CONFIG),
        ("pyproject.toml", OWN_PYPROJECT_CONFIG),
    ])
    def test_keeps_the_repo_own_mutmut_config_untouched(self, tmp_path, own_config_file, own_config):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        (tree / own_config_file).write_text(own_config)
        files_during_run = []

        def run(command, deadline, cwd, env):
            files_during_run.append(sorted(path.name for path in Path(cwd).glob("*.*")))
            files_during_run.append((Path(cwd) / own_config_file).read_text())
            return DeadlineResult(killed=False, returncode=0)

        tools = MutmutTools(run=run, read=no_mutmut_read)
        measure_python_mutation(str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, tools)

        assert files_during_run == [[own_config_file], own_config]

    @pytest.mark.parametrize("config_file, malformed_config", [
        ("setup.cfg", "source_paths=pkg/\n"),
        ("pyproject.toml", "[tool.mutmut\n"),
    ])
    def test_preserves_malformed_repo_configuration_for_mutmut_to_report(self, tmp_path, config_file, malformed_config):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        config = tree / config_file
        config.write_text(malformed_config)
        diagnostic = f"invalid configuration in {config_file}"

        def run(command, deadline, cwd, env):
            assert cwd == tree
            assert config.read_text() == malformed_config
            assert sorted(path.name for path in tree.glob("*.*")) == [config_file]
            return DeadlineResult(killed=False, returncode=1, stderr=diagnostic)

        result = measure_python_mutation(
            tree, {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES,
            MutmutTools(run=run, read=no_mutmut_read),
        )

        [ask] = result["asks"]
        assert ask["failed_paths"] == ["pkg/price.py"]
        assert diagnostic in ask["reason"]
        assert config.read_text() == malformed_config


class TestDeadlineKill:
    @pytest.mark.parametrize(("remaining", "readback_reserve"), [(0.5, 0.05), (10, 1), (100, 5)])
    def test_reserves_the_readback_window_within_the_mutation_deadline(
        self, tmp_path, monkeypatch, remaining, readback_reserve,
    ):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        deadline = 100 + remaining
        monkeypatch.setattr(mutation_python, "time", SimpleNamespace(monotonic=lambda: 100))
        cutoffs = []

        def run(command, cutoff, cwd, env):
            cutoffs.append(cutoff)
            return DeadlineResult(killed=False, returncode=0)

        run_mutmut_batch(tree, "pkg/price.py", [(2, 3)], deadline, MutmutTools(run=run, read=run))

        assert cutoffs == pytest.approx([deadline - readback_reserve, deadline])

    def test_reports_every_remaining_file_without_counting_unrun_mutants(self, tmp_path, monkeypatch):
        tree = write_tree(tmp_path, {"one.py": PRICE_SOURCE, "two.py": PRICE_SOURCE, "three.py": PRICE_SOURCE}, WEAK_TEST)
        monkeypatch.setattr(mutation_python, "time", SimpleNamespace(monotonic=lambda: 90))
        runner = FakePytestRun(returncode=None, killed=True, stdout="")
        reader = FakePytestRun(returncode=None, killed=True, stdout="")
        changed = {f"pkg/{name}.py": [(2, 3)] for name in ("one", "two", "three")}

        result = measure_python_mutation(tree, changed, 100, MutmutTools(run=runner, read=reader))

        assert len(runner.calls) == 1
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 3}
        assert result["mutants_not_run"] == [
            {"file": path, "lines": "2-3", "label": NOT_RUN_LABEL} for path in sorted(changed)
        ]
        assert result["asks"] == []

    def test_reports_unfinished_ranges_without_launching_readback_at_the_deadline(self, tmp_path, monkeypatch):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        deadline = 100
        now = 90
        monkeypatch.setattr(mutation_python, "time", SimpleNamespace(monotonic=lambda: now))
        reader = FakePytestRun(stdout="")

        def finish_mutation(command, run_deadline, cwd, env):
            nonlocal now
            now = deadline
            return DeadlineResult(killed=False, returncode=0)

        batch = run_mutmut_batch(
            tree, "pkg/price.py", [(2, 3)], deadline, MutmutTools(run=finish_mutation, read=reader),
        )

        assert reader.calls == []
        assert batch.not_run == [(2, 3)]
        assert batch.is_deadline_hit

    def test_keeps_reported_unchecked_ranges_when_readback_times_out_after_listing_a_function(self, tmp_path):
        tree = write_tree(tmp_path, {"mod.py": MODULE_SOURCE}, WEAK_TEST)
        stdout = "\n".join([json.dumps(["x_first", "not checked", None]), json.dumps(["x_first", None, None]), ""])
        tools = MutmutTools(run=FakePytestRun(), read=FakePytestRun(returncode=None, killed=True, stdout=stdout))

        batch = run_mutmut_batch(tree, "pkg/mod.py", [(2, 2), (5, 5)], time.monotonic() + FIVE_MINUTES, tools)

        assert batch.not_run == [(2, 2), (5, 5)]
        assert batch.is_deadline_hit

    def test_does_not_launch_mutmut_at_the_deadline_and_reports_the_unfinished_range(self, tmp_path, monkeypatch):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        deadline = 100
        monkeypatch.setattr(mutation_python, "time", SimpleNamespace(monotonic=lambda: deadline))
        launched = FakePytestRun()
        reader = FakePytestRun()
        price = "pkg/price.py"

        result = measure_python_mutation(tree, {price: [(2, 3)]}, deadline, MutmutTools(run=launched, read=reader))

        assert launched.calls == reader.calls == []
        assert result["mutants_not_run"] == [{"file": price, "lines": "2-3", "label": NOT_RUN_LABEL}]
        assert result["surviving_mutants"] == result["asks"] == []

    def test_preserves_a_later_files_verdict_when_the_group_times_out(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE, "tax.py": TAX_SOURCE})
        (tree / "tests/test_tax.py").write_text(TAX_TEST)
        diff = show_text("pkg.tax.x_tax__mutmut_1", "survived", "return total * 2", "return total * 3")

        def read(command, deadline, cwd, env):
            if command[-3] == "pkg/tax.py":
                stdout = json.dumps(["x_tax", "survived", diff])
                return DeadlineResult(killed=False, returncode=0, stdout=stdout)
            return DeadlineResult(killed=False, returncode=0)

        tools = MutmutTools(
            run=lambda *args: DeadlineResult(killed=True),
            read=read,
        )
        changed = {"pkg/price.py": [(2, 3)], "pkg/tax.py": [(2, 2)]}
        result = measure_python_mutation(str(tree), changed, time.monotonic() + FIVE_MINUTES, tools)

        assert result["surviving_mutants"] == [record("pkg/tax.py", 2, "return total * 3")]
        assert result["mutants_not_run"] == [{"file": "pkg/price.py", "lines": "2-3", "label": NOT_RUN_LABEL}]
        assert result["asks"] == []

    def test_marks_ranges_not_run_when_mutmut_readback_reaches_the_deadline(self, tmp_path):
        tree = write_tree(tmp_path, {"mod.py": MODULE_SOURCE}, WEAK_TEST)
        deadline = time.monotonic() + FIVE_MINUTES
        read_deadlines = []

        def timed_read(command, read_deadline, cwd, env):
            read_deadlines.append(read_deadline)
            return DeadlineResult(killed=True)

        tools = MutmutTools(
            run=lambda command, deadline, cwd, env: DeadlineResult(killed=False, returncode=0),
            read=timed_read,
        )
        batch = run_mutmut_batch(str(tree), "pkg/mod.py", [(2, 2), (5, 5)], deadline, tools)

        assert batch.not_run == [(2, 2), (5, 5)]
        assert batch.is_deadline_hit
        assert read_deadlines == [deadline]

    def test_keeps_completed_mutants_when_mutmut_readback_reaches_the_deadline(self, tmp_path):
        tree = write_tree(tmp_path, {"mod.py": MODULE_SOURCE}, WEAK_TEST)
        diff = show_text("pkg.mod.x_first__mutmut_1", "survived", "return value + 1", "return value - 1")
        stdout = "\n".join([
            json.dumps(["x_first", "survived", diff]),
            json.dumps(["x_first", None, None]),
            '["x_second", "killed",',
        ])
        tools = MutmutTools(
            run=lambda command, deadline, cwd, env: DeadlineResult(killed=False, returncode=0),
            read=lambda command, deadline, cwd, env: DeadlineResult(killed=True, stdout=stdout),
        )
        batch = run_mutmut_batch(str(tree), "pkg/mod.py", [(2, 2), (5, 5)], time.monotonic() + FIVE_MINUTES, tools)

        assert batch.survivors == [record("pkg/mod.py", 2, "return value - 1")]
        assert batch.not_run == [(5, 5)]
        assert batch.is_deadline_hit

    def test_should_recover_saved_native_rows_once_when_the_combined_launch_times_out(self, tmp_path):
        tree = write_tree(tmp_path, {"mod.py": MODULE_SOURCE}, WEAK_TEST)
        deadline = time.monotonic() + FIVE_MINUTES
        diff = show_text("pkg.mod.x_first__mutmut_1", "survived", "return value + 1", "return value - 1")
        saved_rows = "\n".join([
            json.dumps(["x_first", "survived", diff]),
            json.dumps(["x_first", None, None]),
            "",
        ])
        launches = []

        def timed_out(command, cutoff, cwd, env):
            launches.append(("mutation", cutoff))
            return DeadlineResult(killed=True)

        def timed_out_separate_run(command, cutoff, cwd, env):
            launches.append(("standalone mutation", cutoff))
            return DeadlineResult(killed=True)

        def read_saved_rows(command, cutoff, cwd, env):
            launches.append(("readback", cutoff))
            assert Path(cwd) == tree
            return DeadlineResult(killed=False, returncode=0, stdout=saved_rows)

        tools = MutmutTools(run=timed_out_separate_run, read=read_saved_rows, combine=timed_out)
        batch = run_mutmut_batch(str(tree), "pkg/mod.py", [(2, 2), (5, 5)], deadline, tools)

        assert batch.survivors == [record("pkg/mod.py", 2, "return value - 1")]
        assert batch.not_run == [(5, 5)]
        assert batch.is_deadline_hit
        assert [operation for operation, _cutoff in launches] == ["mutation", "readback"]
        assert launches[0][1] < launches[1][1] == deadline

    def test_does_not_start_combined_run_recovery_at_the_deadline(self, tmp_path, monkeypatch):
        tree = write_tree(tmp_path, {"mod.py": MODULE_SOURCE}, WEAK_TEST)
        deadline = 100
        now = 90
        monkeypatch.setattr(mutation_python, "time", SimpleNamespace(monotonic=lambda: now))
        reader = FakePytestRun(stdout="")

        def expire(command, cutoff, cwd, env):
            nonlocal now
            now = deadline
            return DeadlineResult(killed=True)

        batch = run_mutmut_batch(tree, "pkg/mod.py", [(2, 2), (5, 5)], deadline,
                                 MutmutTools(combine=expire, read=reader))

        assert reader.calls == []
        assert batch.not_run == [(2, 2), (5, 5)]
        assert batch.is_deadline_hit

    @pytest.mark.parametrize("expires_before_targets", [True, False])
    def test_does_not_start_shared_mutation_when_the_deadline_expires(self, tmp_path, monkeypatch, expires_before_targets):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE, "tax.py": TAX_SOURCE})
        (tree / "tests/test_tax.py").write_text(TAX_TEST)
        deadline = 100
        now = deadline if expires_before_targets else 90
        sources_read = []
        read_text = Path.read_text

        def read_source(path, *args, **kwargs):
            nonlocal now
            if path.parent == tree / "pkg" and path.name in {"price.py", "tax.py"}:
                sources_read.append(path.name)
                if path.name == "tax.py":
                    now = deadline
            return read_text(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", read_source)
        monkeypatch.setattr(mutation_python, "time", SimpleNamespace(monotonic=lambda: now))
        launched = FakePytestRun()
        changed = {"pkg/price.py": [(2, 3)], "pkg/tax.py": [(2, 2)]}

        result = measure_python_mutation(tree, changed, deadline, MutmutTools(run=launched, read=no_mutmut_read))

        assert launched.calls == []
        assert sources_read == ([] if expires_before_targets else ["price.py", "tax.py"])
        assert result["mutants_not_run"] == [
            {"file": "pkg/price.py", "lines": "2-3", "label": NOT_RUN_LABEL},
            {"file": "pkg/tax.py", "lines": "2-2", "label": NOT_RUN_LABEL},
        ]

    def test_keeps_completed_readback_if_the_reader_fails_after_mutmut_timed_out(self, tmp_path):
        tree = write_tree(tmp_path, {"mod.py": MODULE_SOURCE}, WEAK_TEST)
        diff = show_text("pkg.mod.x_first__mutmut_1", "survived", "return value + 1", "return value - 1")
        stdout = "\n".join([
            json.dumps(["x_first", "survived", diff]),
            json.dumps(["x_first", None, None]),
            "",
        ])
        readback = DeadlineResult(killed=False, returncode=1, stdout=stdout, stderr="mutant data could not be read")
        tools = MutmutTools(
            run=lambda command, deadline, cwd, env: DeadlineResult(killed=True),
            read=lambda command, deadline, cwd, env: readback,
        )
        batch = run_mutmut_batch(str(tree), "pkg/mod.py", [(2, 2), (5, 5)], time.monotonic() + FIVE_MINUTES, tools)

        assert batch.survivors == [record("pkg/mod.py", 2, "return value - 1")]
        assert batch.not_run == [(5, 5)]
        assert batch.is_deadline_hit

    def test_keeps_recorded_mutants_and_lists_the_unrun_function_as_not_run(self, tmp_path):
        tree = write_tree(tmp_path, {"mod.py": MODULE_SOURCE}, WEAK_TEST)
        rows = [
            ["x_first", "killed", show_text("a", "killed", "return value + 1", "return value + 2")],
            ["x_first", "survived", show_text("b", "survived", "return value + 1", "return value - 1")],
            ["x_second", "not checked", None],
        ]
        readback = DeadlineResult(killed=False, returncode=0, stdout="\n".join(map(json.dumps, rows)))
        tools = MutmutTools(
            run=lambda command, deadline, cwd, env: DeadlineResult(killed=True),
            read=lambda command, deadline, cwd, env: readback,
        )
        result = measure_python_mutation(
            str(tree), {"pkg/mod.py": [(2, 2), (5, 5)]}, time.monotonic() + FIVE_MINUTES, tools,
        )
        assert result["mutation_summary"] == {"killed": 1, "survived": 1, "not_run_ranges": 1}
        assert result["surviving_mutants"] == [record("pkg/mod.py", 2, "return value - 1")]
        assert result["mutants_not_run"] == [{"file": "pkg/mod.py", "lines": "5-5", "label": NOT_RUN_LABEL}]


class TestMutmutCannotRun:
    def test_retries_failed_batch_individually_to_attribute_the_failure(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE, "tax.py": TAX_SOURCE})
        (tree / "tests/test_tax.py").write_text(TAX_TEST)
        seen = []
        price_pattern, tax_pattern = "pkg.price.x_discount__mutmut_*", "pkg.tax.x_tax__mutmut_*"

        def run(command, deadline, cwd, env):
            patterns = command[len(mutation_python.MUTMUT_COMMAND) + 1:]
            seen.append(patterns)
            if price_pattern in patterns:
                return DeadlineResult(killed=False, returncode=1, stderr="price runner failed")
            return DeadlineResult(killed=False, returncode=0)

        tools = MutmutTools(run=run, read=no_mutmut_read)
        changed = {"pkg/price.py": [(2, 3)], "pkg/tax.py": [(2, 2)]}
        result = measure_python_mutation(str(tree), changed, time.monotonic() + FIVE_MINUTES, tools)

        assert seen == [[price_pattern, tax_pattern], [price_pattern], [tax_pattern]]
        assert [item["file"] for item in result["surviving_mutants"]] == ["pkg/price.py"]
        assert result["asks"][0]["failed_paths"] == ["pkg/price.py"]

    def test_preserves_the_real_mutmut_suite_import_error(self, tmp_path):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, BROKEN_TEST)

        with pytest.raises(ToolError, match=r"ModuleNotFoundError: No module named 'not_a_real_module'"):
            run_mutmut_batch(str(tree), "pkg/price.py", [(2, 3)], time.monotonic() + FIVE_MINUTES)

    def test_gives_a_flagged_pessimistic_record_per_changed_file_and_one_ask(self, tmp_path):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE, "tax.py": TAX_SOURCE}, BROKEN_TEST)
        selectors = []

        def failed_launch(command, deadline, cwd, env):
            selectors.extend(json.loads(command[command.index("--run") + 1]))
            return DeadlineResult(killed=False, returncode=1, stderr="suite import failed")

        def unexpected_launch(*args):
            pytest.fail("a configured file should use combined mutation and readback")

        tools = MutmutTools(run=unexpected_launch, read=unexpected_launch, combine=failed_launch)
        changed = {"pkg/price.py": [(2, 3)], "pkg/tax.py": [(2, 2)]}
        result = measure_python_mutation(str(tree), changed, time.monotonic() + FIVE_MINUTES, tools)

        assert selectors == ["pkg.price.x_discount__mutmut_*", "pkg.tax.x_tax__mutmut_*"]
        survivors = sorted(result["surviving_mutants"], key=lambda item: item["file"])
        assert [(item["file"], item["pessimistic"], item["status"]) for item in survivors] == [
            ("pkg/price.py", True, "mutmut could not run"),
            ("pkg/tax.py", True, "mutmut could not run"),
        ]
        assert result["mutation_summary"]["survived"] == 2
        [ask] = result["asks"]
        assert (ask["tool"], ask["metric"], ask["choices"]) == ("mutmut", "mutation", ["fix now", "defer"])
        assert sorted(ask["failed_paths"]) == ["pkg/price.py", "pkg/tax.py"]
        assert "suite import failed" in ask["reason"]

    @pytest.mark.parametrize("combined", [False, True])
    def test_gives_a_record_and_an_ask_when_mutmut_crashes_with_no_output(self, tmp_path, combined):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        crashed = FakePytestRun(returncode=139, stdout="")
        tools = MutmutTools(
            run=crashed, read=no_mutmut_read, combine=crashed if combined else None,
        )
        result = measure_python_mutation(
            str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, tools,
        )
        [survivor] = result["surviving_mutants"]
        assert (survivor["pessimistic"], survivor["status"], survivor["label"]) == (
            True, "mutmut could not run", DEFERRED_LABEL,
        )
        [ask] = result["asks"]
        assert (ask["tool"], ask["failed_paths"]) == ("mutmut", ["pkg/price.py"])
        assert "mutmut crashed with no output on pkg/price.py" in ask["reason"]

    def test_declared_configuration_does_not_discover_unrelated_test_links(self, tmp_path):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        (tree / "tests/test_unrelated.py").symlink_to("missing.py")
        run = FakePytestRun()

        result = measure_python_mutation(tree, {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES,
                                         MutmutTools(run=run, read=no_mutmut_read))

        assert len(run.calls) == 1
        assert result["asks"] == []


    def test_gives_a_record_and_an_ask_when_reading_the_verdicts_fails(self, tmp_path):
        tree = write_tree(tmp_path, {"mod.py": MODULE_SOURCE}, WEAK_TEST)

        def fail(*args):
            return DeadlineResult(killed=False, returncode=1, stderr="Could not read the mutation results")

        tools = MutmutTools(
            run=lambda command, deadline, cwd, env: DeadlineResult(killed=False, returncode=0),
            read=fail,
        )
        changed = {"pkg/mod.py": [(2, 2)], "pkg/other.py": [(1, 1)]}
        (tree / "pkg/other.py").write_text("")

        result = measure_python_mutation(str(tree), changed, time.monotonic() + FIVE_MINUTES, tools)

        assert [item["file"] for item in result["surviving_mutants"]] == ["pkg/mod.py"]
        [ask] = result["asks"]
        assert "Could not read the mutation results" in ask["reason"]


class FakePytestRun:
    """Stands in for `run_until` running the related tests:
    records each call and ends with `returncode`."""

    def __init__(self, returncode: int | None = 0, stdout="2 passed in 0.31s\n", *, killed=False):
        self.calls = []
        self.result = DeadlineResult(killed=killed, returncode=returncode, stdout=stdout)

    def __call__(self, command, deadline, cwd, env):
        self.calls.append((command, Path(cwd)))
        return self.result


@pytest.fixture
def python_estimate(tmp_path):
    """Estimates pkg/price.py lines 2-3 with a fake test run,
    under a clock reading 20.0 s then 21.25 s; returns the tree,
    the fake and the estimate."""
    def run(fake):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        readings = iter([20.0, 21.25])
        estimate = estimate_python_file(
            str(tree), "pkg/price.py", [(2, 3)], time.monotonic() + FIVE_MINUTES,
            tools=MutmutTools(run=fake, clock=lambda: next(readings)),
        )
        return tree, fake, estimate

    return run


class TestMutmutEstimate:
    @pytest.mark.parametrize(("source", "changed_line", "expected"), [
        ('@deco\ndef discount(total):\n    return total - 10\n', 3, {"x_discount": (1, 3)}),
        ('@(\n    deco\n)\ndef discount(total):\n    return total - 10\n', 5, {"x_discount": (1, 5)}),
        ('def first():\n    return 1\n    # Footer for first.\n\ndef discount(total):\n    return total - 10\n',
         6, {"x_discount": (5, 6)}),
    ], ids=["first-line-decorator", "multiline-decorator", "previous-function-footer"])
    def test_maps_mutated_functions_to_their_exact_source_span(self, source, changed_line, expected):
        assert mutation_python.touched_functions(source, [(changed_line, changed_line)]) == expected

    @pytest.mark.parametrize(("lines", "changed_line", "expected"), [
        (['def discount(total):', '    R"""Describe pricing.', '    """  # End.', '    return total - 10'], 3, {}),
        (["def discount(total):", "    U'''Describe pricing.", "    '''", "    return total - 10"], 2, {}),
        (['def discount(total): """Describe pricing.', '    Pricing notes.', '    """'], 2, {}),
        (['def discount(total):', '    """Describe pricing.', '    Pricing notes.',
          '    """; return total - 10'], 3, {}),
        (['BASE_PRICE = 100', *[''] * 7, 'def discount(total):', '    """Describe pricing.',
          '    """', '    return total - 10'], 11, {}),
        (['def discount(total):', '    """Describe pricing."""', '    return total - 10'], 2,
         {"x_discount": (1, 3)}),
    ], ids=["raw-closing-comment", "unicode-single-quotes", "signature-then-docstring",
            "body-before-closing-code", "late-docstring", "single-line-triple-quote"])
    def test_distinguishes_mutable_source_lines_from_multiline_docstring_lines(self, lines, changed_line, expected):
        source = '\n'.join([*lines, ''])

        assert mutation_python.touched_functions(source, [(changed_line, changed_line)]) == expected

    def test_includes_leading_comments_separated_from_a_function_by_a_blank_line(self):
        source = "BASE_PRICE = 100\n# Discount policy\n\ndef discount(total): return total - 10\n"

        assert mutation_python.touched_functions(source, [(4, 4)]) == {"x_discount": (2, 4)}

    @pytest.mark.parametrize("ranges", [[(1, 3), (6, 8)], [(6, 6)], [(7, 7)], [(8, 8)]],
                             ids=["full-docstrings", "opening", "interior", "closing"])
    def test_skips_mutmut_and_pytest_for_docstring_only_edits(self, tmp_path, ranges):
        source = '\n'.join([
            '"""Describe the pricing module.', 'List its pricing rules.', '"""', '',
            'def discount(total):', '    r"""Describe pricing.',
            '    Explain the price cutoff.', '    Price après réduction."""', '    return total - 10', '',
        ])
        tree = unconfigured_tree(tmp_path, {"price.py": source})
        price = "pkg/price.py"
        deadline = time.monotonic() + FIVE_MINUTES
        seen = []
        fake = FakePytestRun()

        assert mutation_python.touched_functions(source, [(7, 9)]) == {"x_discount": (5, 9)}
        measure_python_mutation(str(tree), {price: [(7, 9)]}, deadline, recording_tools(seen))
        assert seen == [[price]]
        seen.clear()

        estimate = estimate_python_file(tree, price, ranges, deadline, tools=MutmutTools(run=fake))
        result = measure_python_mutation(str(tree), {price: ranges}, deadline, recording_tools(seen))

        assert (fake.calls, estimate.test_seconds, estimate.mutants, seen) == ([], 0, 0, [])
        assert (result["surviving_mutants"], result["asks"]) == ([], [])

    @pytest.mark.parametrize(("lines", "changed_line"), [
        (['def discount(total):', '    """Describe pricing.', '    Pricing notes.',
          '    Price après réduction."""; return total - 10'], 4),
        (['def discount(', '    total=100', '): """Describe pricing.',
          '    Pricing notes.', '    """'], 3),
        (['def discount(total):', '    """Describe pricing.', '    Pricing notes.',
          '    """ "Terms apply."', '    return total - 10'], 4),
        (['def discount(total):', '    "Describe pricing."', '    return total - 10'], 2),
    ], ids=["code-on-closing", "signature-on-opening", "concatenated-string", "ordinary-string"])
    def test_keeps_mutation_when_a_changed_docstring_line_can_mutate(self, lines, changed_line):
        source = '\n'.join([*lines, ''])

        assert mutation_python.touched_functions(source, [(changed_line, changed_line)]) == {
            "x_discount": (1, len(lines)),
        }

    def test_does_not_time_pytest_for_a_comment_outside_every_function(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price-report.py": "# Report pricing\n" + PRICE_SOURCE})
        fake = FakePytestRun()

        estimate = estimate_python_file(
            tree, "pkg/price-report.py", [(1, 1)], time.monotonic() + FIVE_MINUTES,
            tools=MutmutTools(run=fake),
        )

        assert (fake.calls, estimate.test_seconds, estimate.mutants) == ([], 0, 0)

    def test_times_auto_selected_tests_with_xdist_disabled(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        fake = FakePytestRun()

        estimate_python_file(
            tree, "pkg/price.py", [(2, 3)], time.monotonic() + FIVE_MINUTES,
            tools=MutmutTools(run=fake),
        )

        [(command, cwd)] = fake.calls
        assert (command[-4:], cwd) == (["pytest", "-n", "0", "tests/test_price.py"], tree)

    def test_runs_the_tests_naming_the_changed_file_once_with_pytest(self, python_estimate):
        tree, fake, _ = python_estimate(FakePytestRun())

        [(command, cwd)] = fake.calls
        pinned_environment = MUTMUT_COMMAND[:-2]
        assert command[:len(pinned_environment)] == pinned_environment
        pytest_command = command[len(pinned_environment):]
        if pytest_command[:1] == ["--"]:
            pytest_command = pytest_command[1:]
        assert (pytest_command, cwd) == (["python", "-m", "pytest", "tests/test_price.py"], tree)

    def test_takes_the_test_time_from_the_wall_time_of_that_run(self, python_estimate):
        _, _, estimate = python_estimate(FakePytestRun())

        assert estimate.test_seconds == 1.25

    def test_estimates_mutants_from_changed_executable_lines_saying_mutmut_cannot_list_them(self, python_estimate):
        _, _, estimate = python_estimate(FakePytestRun())

        assert estimate.mutants == 2 * ASSUMED_MUTANTS_PER_LINE
        assert estimate.mutant_source == (
            f"estimated as 2 changed executable lines x {ASSUMED_MUTANTS_PER_LINE} mutants per line "
            "(assumed: no documented per-line count): mutmut cannot list mutants without running them"
        )

    def test_raises_a_tool_error_quoting_pytest_when_the_related_tests_fail(self, python_estimate):
        with pytest.raises(ToolError, match="1 failed"):
            python_estimate(FakePytestRun(returncode=1, stdout="E   assert 150 == 140\n1 failed in 0.20s\n"))

    def test_rejects_the_baseline_when_the_related_tests_hit_the_deadline(self, python_estimate):
        with pytest.raises(ToolError, match=r"pkg/price\.py.*deadline"):
            python_estimate(FakePytestRun(returncode=None, stdout=".", killed=True))


def fixed_python_estimate(test_seconds, mutants):
    def estimate(tree, path, ranges, deadline):
        return MutationEstimate(test_seconds=test_seconds, mutants=mutants, mutant_source="estimated")

    return estimate


@pytest.fixture
def discount_forecast():
    return discount_forecast_result([
        discount_forecast_row(1, 4.0, discount_diff(PRICE_SOURCE.replace("total - 10", "total + 10"))),
        discount_forecast_row(2, None, discount_diff(PRICE_SOURCE.replace("total - 10", "total - 11"))),
    ])


def discount_diff(mutated_source):
    return "\n".join(unified_diff(
        PRICE_SOURCE.splitlines(), mutated_source.splitlines(), fromfile="price.py", tofile="price.py", lineterm="",
    ))


def discount_forecast_row(number, seconds, diff):
    return {"mutant": f"price.x_discount__mutmut_{number}", "test_seconds": seconds, "path": "price.py", "diff": diff}


def discount_forecast_result(rows):
    return DeadlineResult(killed=False, returncode=0, stdout=json.dumps(rows))


def discount_readback(variants):
    rows = []
    for mutant, status, replacement in variants:
        diff = discount_diff(PRICE_SOURCE.replace("        return total - 10", replacement))
        rows.append(["x_discount", status, diff, mutant])
    rows.append(["x_discount", None, None])
    return DeadlineResult(killed=False, returncode=0, stdout="\n".join(map(json.dumps, rows)) + "\n")


@pytest.fixture
def native_mutation_budget(tmp_path, monkeypatch):
    root = tmp_path / "checkout"
    (root / "tests").mkdir(parents=True)
    (root / "price.py").write_text(PRICE_SOURCE)
    (root / "tests/test_price.py").write_text(PATH_LOADED_WEAK_TEST)
    clock = SimpleNamespace(monotonic=lambda: 100)
    monkeypatch.setattr(mutation_python, "time", clock)
    monkeypatch.setattr(mutation_budget, "time", clock)
    calls = []

    def measure(budget, forecast, readback=None, *, changed=None, mutation_result=None):
        seconds = budget.seconds
        def run(command, deadline, cwd, env):
            args = command[command.index("--") + 1:]
            folder = Path(cwd)
            calls.append((args, deadline, folder, mutmut_source_paths(folder), mutmut_test_selection(folder)))
            if args[:2] == ["python", "-c"] and Path(args[3]).name == "mutmut_forecast.py":
                return forecast
            return mutation_result or DeadlineResult(killed=False, returncode=0)

        def read(*args):
            assert seconds is None or seconds > 0, "an expired budget should leave readback unstarted"
            if callable(readback):
                return readback(*args)
            return readback or no_mutmut_read(*args)

        if changed is None:
            changed = {"checkout/price.py": [(3, 3)]}
        deadline = float("inf") if seconds is None else 100 + seconds
        return measure_python_mutation(
            tmp_path, changed, deadline,
            MutmutTools(run=run, clock=clock.monotonic, read=read),
            budget=budget,
        )

    return root, measure, calls


class TestNativeMutmutBudget:
    def test_ranked_native_run_skips_changes_outside_mutable_functions(self, native_mutation_budget, discount_forecast):
        root, measure, calls = native_mutation_budget
        (root / "tax.py").write_text("TAX_RATE = 2\n\n" + TAX_SOURCE)
        (root / "tests/test_tax.py").write_text("from tax import TAX_RATE\n")
        readback = discount_readback([
            ("price.x_discount__mutmut_1", "killed", "        return total + 10"),
            ("price.x_discount__mutmut_2", "killed", "        return total - 11"),
        ])

        result = measure(
            RankedMutationBudget(6, None), discount_forecast, readback,
            changed={"checkout/tax.py": [(1, 1)], "checkout/price.py": [(3, 3)]},
        )

        assert len(calls) == 2
        assert all(sources == ["price.py"] for _, _, _, sources, _ in calls)
        assert [entry["file"] for entry in result["mutation_estimates"]] == ["checkout/price.py"]
        assert result["mutation_summary"] == {"killed": 2, "survived": 0, "not_run_ranges": 0}
        assert result["asks"] == []

    def test_ranked_native_run_reports_expired_budget_before_launch(self, native_mutation_budget, discount_forecast):
        root, measure, calls = native_mutation_budget

        result = measure(RankedMutationBudget(0, None), discount_forecast)

        assert calls == []
        assert result["mutants_not_run"] == [{
            "file": "checkout/price.py", "lines": "3-3", "label": NO_TIME_TO_ESTIMATE,
        }]
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 1}
        assert result["mutation_estimates"] == result["asks"] == []
        assert not (root / "mutants").exists()

    def test_keeps_the_native_range_unfinished_if_run_times_out_and_readback_raises(
        self, native_mutation_budget, discount_forecast,
    ):
        _, measure, _ = native_mutation_budget

        def fail_to_start_reader(*args):
            raise ToolError("could not start mutant readback")

        result = measure(
            MutationBudget(6, None), discount_forecast, fail_to_start_reader, mutation_result=DeadlineResult(killed=True),
        )

        assert result["mutants_not_run"] == [{"file": "checkout/price.py", "lines": "3-3", "label": NOT_RUN_LABEL}]
        assert result["surviving_mutants"] == result["asks"] == []

    def test_names_the_source_file_when_a_completed_native_run_returns_malformed_readback(
        self, native_mutation_budget, discount_forecast,
    ):
        _, measure, _ = native_mutation_budget
        readback = DeadlineResult(killed=False, returncode=0, stdout="broken\n")

        result = measure(MutationBudget(6, None), discount_forecast, readback)

        [ask] = result["asks"]
        assert ask["failed_paths"] == ["checkout/price.py"]
        assert "invalid mutmut readback for price.py" in ask["reason"]

    def test_keeps_the_native_range_unfinished_when_readback_names_the_wrong_owner(
        self, native_mutation_budget, discount_forecast,
    ):
        _, measure, _ = native_mutation_budget
        wrong_owner = ["x_stranger", "killed", None, "price.x_discount__mutmut_1"]
        readback = DeadlineResult(killed=False, returncode=0, stdout=json.dumps(wrong_owner) + "\n")

        result = measure(MutationBudget(6, None), discount_forecast, readback)

        assert result["mutants_not_run"] == [{
            "file": "checkout/price.py", "lines": "3-3", "label": "not run (incomplete mutation results)",
        }]
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 1}
        assert result["asks"] == []

    def test_reports_invalid_source_and_still_measures_the_other_file(self, native_mutation_budget, discount_forecast):
        root, measure, _ = native_mutation_budget
        (root / "broken.py").write_text("def broken():\n    return +\n")
        (root / "tests/test_broken.py").write_text("from broken import broken\n")
        readback = discount_readback([
            ("price.x_discount__mutmut_1", "killed", "        return total + 10"),
            ("price.x_discount__mutmut_2", "killed", "        return total - 11"),
        ])

        result = measure(
            MutationBudget(6, None), discount_forecast, readback,
            changed={"checkout/price.py": [(3, 3)], "checkout/broken.py": [(1, 1)]},
        )

        [ask] = result["asks"]
        assert ask["failed_paths"] == ["checkout/broken.py"]
        assert "could not find Mutmut targets in checkout/broken.py: invalid syntax" in ask["reason"]
        assert result["mutation_summary"] == {"killed": 2, "survived": 1, "not_run_ranges": 0}

    @pytest.mark.parametrize(("seconds", "admitted"), [(6, True), (3, False)], ids=["fits", "exceeds-budget"])
    def test_admits_python_mutants_by_their_assigned_test_time(
        self, native_mutation_budget, discount_forecast, seconds, admitted,
    ):
        root, measure, calls = native_mutation_budget
        readback = discount_readback([
            ("price.x_discount__mutmut_1", "killed", "        return total + 10"),
            ("price.x_discount__mutmut_2", "no tests", "        return total - 11"),
        ])

        result = measure(MutationBudget(seconds, None), discount_forecast, readback)

        assert len(result["mutation_estimates"]) == 1, "the native forecast should yield a file estimate"
        [estimate] = result["mutation_estimates"]
        assert (estimate["file"], estimate["mutants"], estimate["estimate_seconds"], estimate["ran"]) == (
            "checkout/price.py", 2, 4.0, admitted,
        )
        assert len(calls) == 1 + admitted
        forecast_args, _, folder, sources, tests = calls[0]
        assert forecast_args[:2] == ["python", "-c"]
        assert Path(forecast_args[3]).name == "mutmut_forecast.py"
        assert json.loads(forecast_args[-1]) == ["price.x_discount__mutmut_*"]
        assert (folder, sources, tests) == (root, ["price.py"], ["tests/test_price.py"])
        assert result["asks"] == []
        if admitted:
            run_args, _, run_folder, run_sources, run_tests = calls[1]
            assert run_args[:2] == ["mutmut", "run"]
            assert set(run_args[2:]) == {"price.x_discount__mutmut_1", "price.x_discount__mutmut_2"}
            assert (run_folder, run_sources, run_tests) == (root, sources, tests)
            assert result["mutation_summary"] == {"killed": 1, "survived": 1, "not_run_ranges": 0}
        else:
            assert result["surviving_mutants"] == []
            assert result["mutants_not_run"] == [{
                "file": "checkout/price.py", "lines": "3-3",
                "label": "mutation: not run, estimate 0.1 min (test time 2.0 s x 2 mutants)",
            }]
            assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 1}
        assert all(deadline <= 100 + seconds for _, deadline, *_ in calls)

    def test_forecasts_only_mutable_files_and_their_tests(self, native_mutation_budget, discount_forecast):
        root, measure, calls = native_mutation_budget
        (root / "tax.py").write_text("TAX_RATE = 2\n\n" + TAX_SOURCE)
        (root / "tests/test_tax.py").write_text("from tax import TAX_RATE\n")

        result = measure(
            MutationBudget(3, None), discount_forecast,
            changed={"checkout/price.py": [(3, 3)], "checkout/tax.py": [(1, 1)]},
        )

        [(_, _, folder, sources, tests)] = calls
        assert (folder, sources, tests) == (root, ["price.py"], ["tests/test_price.py"])
        assert [entry["file"] for entry in result["mutation_estimates"]] == ["checkout/price.py"]
        assert result["asks"] == []

    def test_constant_only_change_needs_no_generated_mutmut_config(self, native_mutation_budget, discount_forecast):
        root, measure, calls = native_mutation_budget
        (root / "price.py").write_text("DEFAULT_PRICE = 100\n")
        (root / "tests/test_price.py").write_text("from price import DEFAULT_PRICE\n")
        config_directory = root / "setup.cfg"
        config_directory.mkdir()

        result = measure(MutationBudget(6, None), discount_forecast, changed={"checkout/price.py": [(1, 1)]})

        assert calls == []
        assert config_directory.is_dir()
        assert not (root / "mutants").exists()
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 0}
        assert result["mutation_estimates"] == result["asks"] == []

    @pytest.mark.parametrize("seconds", [6, None], ids=["finite-budget", "without-budget"])
    def test_dispatches_only_mutants_on_changed_lines_within_the_budget(self, native_mutation_budget, seconds):
        root, measure, calls = native_mutation_budget
        (root / "price.py").write_text("DEFAULT_THRESHOLD = 100\n\n" + PRICE_SOURCE)
        forecast = discount_forecast_result([
            discount_forecast_row(1, 4.0, discount_diff(PRICE_SOURCE.replace("total - 10", "total + 10"))),
            discount_forecast_row(2, 4.0, discount_diff(PRICE_SOURCE.replace("total > 100", "total > 101"))),
        ])

        def read_with_forecast_locations(command, deadline, cwd, env):
            script = command.index(str(mutation_python.MUTMUT_READBACK))
            assert command[script - 1] == "python"
            assert json.loads(command[script + 3]) == []
            return discount_readback([("price.x_discount__mutmut_1", "killed", "        return total + 10")])

        try:
            result = measure(
                MutationBudget(seconds, None), forecast, read_with_forecast_locations,
                changed={"checkout/price.py": [(5, 5)]},
            )
        except TypeError as error:
            result = error

        assert isinstance(result, dict), f"Expected native mutation results, got {result!r}"
        assert len(result["mutation_estimates"]) == 1
        [estimate] = result["mutation_estimates"]
        assert (estimate["mutants"], estimate["estimate_seconds"], estimate["ran"]) == (1, 4.0, True)
        assert estimate["budget_seconds"] == seconds
        assert len(calls) == 2
        assert calls[1][0] == ["mutmut", "run", "price.x_discount__mutmut_1"]
        assert result["mutation_summary"] == {"killed": 1, "survived": 0, "not_run_ranges": 0}
        assert result["asks"] == []

    @pytest.mark.parametrize(
        "mutated_source", [PRICE_SOURCE.replace("total > 100", "total > 101"), PRICE_SOURCE],
        ids=["outside-changed-line", "identical"],
    )
    def test_skips_mutation_when_every_diff_leaves_the_changed_line_intact(self, native_mutation_budget, mutated_source):
        _, measure, calls = native_mutation_budget
        forecast = discount_forecast_result([discount_forecast_row(1, 4.0, discount_diff(mutated_source))])

        result = measure(MutationBudget(6, None), forecast)

        assert len(calls) == 1
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 0}
        assert result["asks"] == []

    @pytest.mark.parametrize("diff", [
        pytest.param(None, id="missing-diff"),
        pytest.param("--- totals.py\n+++ totals.py\n@@ -3 +3 @@\n-        return total - 10\n+        return total + 10",
                     id="wrong-file-headers"),
        pytest.param("--- price.py\n+++ price.py", id="missing-hunks"),
        pytest.param("--- price.py\n+++ price.py\n@@ invalid @@\n-    return total", id="malformed-hunk"),
        pytest.param("--- price.py\n+++ price.py\nunexpected preamble\n"
                     "@@ -3 +3 @@\n-        return total - 10\n+        return total + 10", id="unexpected-preamble"),
        pytest.param("--- price.py\n+++ price.py\n@@ -0 +1 @@\n-def discount(total):\n+def discount(amount):",
                     id="zero-start-with-source-lines"),
        pytest.param("--- price.py\n+++ price.py\n@@ -2,0 +3 @@\n+        total = round(total)", id="insertion-only"),
        pytest.param("--- price.py\n+++ price.py\n@@ -3 +3 @@\n-        return total - 10\n+        return total + 10\n"
                     "@@ -4 +4,2 @@\n-    return total\n+    return round(total)", id="truncated-later-hunk"),
    ])
    def test_fails_the_file_when_a_forecast_mutant_cannot_be_mapped(self, native_mutation_budget, diff):
        _, measure, calls = native_mutation_budget
        forecast = discount_forecast_result([
            discount_forecast_row(1, 4.0, diff),
        ])

        result = measure(MutationBudget(6, None), forecast)

        assert len(calls) == 1
        assert len(result["surviving_mutants"]) == 1
        [record] = result["surviving_mutants"]
        assert (record["file"], record["line"], record["value"], record["limit"], record["pessimistic"]) == (
            "checkout/price.py", 3, 1, 0, True,
        )

    @pytest.mark.parametrize(
        "returned_variants", [(), (1,), (1, 3), (1, 2, 3)], ids=["none", "partial", "substituted", "extra"],
    )
    def test_marks_changed_lines_incomplete_when_the_results_disagree_with_the_forecast(
        self, native_mutation_budget, discount_forecast, returned_variants,
    ):
        _, measure, _ = native_mutation_budget
        readback = discount_readback([
            (f"price.x_discount__mutmut_{variant}", "killed", "        return total + 10")
            for variant in returned_variants
        ])

        result = measure(MutationBudget(6, None), discount_forecast, readback)

        assert result["mutants_not_run"] == [{
            "file": "checkout/price.py", "lines": "3-3", "label": "not run (incomplete mutation results)",
        }]

    def test_reports_expired_budget_before_preparing_a_mutation_sandbox(self, native_mutation_budget, discount_forecast):
        root, measure, calls = native_mutation_budget

        result = measure(MutationBudget(0, None), discount_forecast)

        assert calls == []
        assert result["surviving_mutants"] == []
        assert result["mutants_not_run"] == [{
            "file": "checkout/price.py", "lines": "3-3", "label": NO_TIME_TO_ESTIMATE,
        }]
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 1}
        assert not (root / "mutants").exists()

    def test_skips_python_file_when_native_forecasting_hits_the_deadline(self, native_mutation_budget):
        _, measure, calls = native_mutation_budget

        result = measure(MutationBudget(6, None), DeadlineResult(killed=True, returncode=None))

        assert len(calls) == 1
        assert result["surviving_mutants"] == result["asks"] == []
        assert result["mutants_not_run"] == [{
            "file": "checkout/price.py", "lines": "3-3",
            "label": "mutation: not run, budget expired while timing the related tests",
        }]
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 1}

    @pytest.mark.parametrize("forecast", [
        DeadlineResult(killed=False, returncode=1, stderr="mutmut could not collect test timings"),
        discount_forecast_result([{
            "mutant": "price.x_discount__mutmut_1", "path": "price.py",
            "diff": discount_diff(PRICE_SOURCE.replace("total - 10", "total + 10")),
        }]),
    ], ids=["preflight-exit", "missing-test-time"])
    def test_fails_the_python_file_when_test_time_cannot_be_forecast(self, native_mutation_budget, forecast):
        _, measure, calls = native_mutation_budget

        result = measure(MutationBudget(6, None), forecast)

        assert len(calls) == 1, "a failed forecast should be the only subprocess call"
        [(args, _, _, _, _)] = calls
        assert args[:2] == ["python", "-c"]
        assert Path(args[3]).name == "mutmut_forecast.py"
        assert result["mutation_estimates"] == []
        assert len(result["surviving_mutants"]) == 1
        [record] = result["surviving_mutants"]
        assert (record["file"], record["status"], record["pessimistic"]) == (
            "checkout/price.py", "mutmut could not run", True,
        )
        assert len(result["asks"]) == 1
        [ask] = result["asks"]
        assert (ask["tool"], ask["failed_paths"]) == ("mutmut", ["checkout/price.py"])


class TestMutmutBudget:
    def test_ranked_declared_configuration_dispatches_higher_ranked_file_first(self, tmp_path, monkeypatch):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE, "tax.py": TAX_SOURCE}, WEAK_TEST)
        elapsed = 0
        clock = SimpleNamespace(monotonic=lambda: elapsed)
        monkeypatch.setattr(mutation_python, "time", clock)
        monkeypatch.setattr(mutation_budget, "time", clock)
        runs = []

        def run(command, deadline, cwd, env):
            nonlocal elapsed
            runs.append(command[-1])
            elapsed += 25
            return DeadlineResult(killed=False, returncode=0)

        result = measure_python_mutation(
            tree, {"pkg/tax.py": [(2, 2)], "pkg/price.py": [(3, 3)]}, 40,
            MutmutTools(run=run, read=no_mutmut_read),
            budget=RankedMutationBudget(40, fixed_python_estimate(4, 5)),
        )

        assert runs == ["pkg.tax.x_tax__mutmut_*"]
        assert [(entry["file"], entry["ran"]) for entry in result["mutation_estimates"]] == [
            ("pkg/tax.py", True), ("pkg/price.py", False),
        ]
        assert result["mutants_not_run"] == [{
            "file": "pkg/price.py", "lines": "3-3",
            "label": "mutation: not run, estimate 0.3 min (test time 4.0 s x 5 mutants)",
        }]
        assert result["asks"] == []

    def test_declared_configuration_estimates_with_the_supplied_runner_and_budget(self, tmp_path, monkeypatch):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        runner = FakePytestRun()
        readings = iter([20.0, 21.25])
        tools = MutmutTools(run=runner, read=no_mutmut_read, clock=lambda: next(readings))

        def unexpected_subprocess(*args, **kwargs):
            pytest.fail("both baseline and mutation must use the supplied runner")

        monkeypatch.setattr(subprocess, "Popen", unexpected_subprocess)
        result = measure_python_mutation(tree, {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES,
                                         tools, budget=MutationBudget(60, None))

        assert len(runner.calls) == 2
        assert "pytest" in runner.calls[0][0]
        [estimate] = result["mutation_estimates"]
        assert (estimate["budget_seconds"], estimate["test_seconds"], estimate["ran"]) == (60, 1.25, True)

    def test_does_not_write_temporary_configuration_when_no_file_fits_budget(self, tmp_path, monkeypatch):
        tree = unconfigured_tree(tmp_path, {"price.py": PRICE_SOURCE})
        written = []
        write_text = Path.write_text

        def record_write(path, *args, **kwargs):
            written.append(path)
            return write_text(path, *args, **kwargs)

        monkeypatch.setattr(Path, "write_text", record_write)
        runner = FakePytestRun()
        result = measure_python_mutation(tree, {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES,
                                         MutmutTools(run=runner, read=no_mutmut_read),
                                         budget=MutationBudget(10, fixed_python_estimate(2, 10)))

        assert runner.calls == []
        assert tree / "setup.cfg" not in written
        assert not result["mutation_estimates"][0]["ran"]

    def test_explains_why_a_constant_only_change_has_no_mutants(self, tmp_path):
        tree = write_tree(tmp_path, {"price.py": "DEFAULT_PRICE = 100\n"}, "from pkg.price import DEFAULT_PRICE\n")
        path = "pkg/price.py"
        launched = FakePytestRun()

        result = measure_python_mutation(
            tree, {path: [(1, 1)]}, time.monotonic() + FIVE_MINUTES,
            MutmutTools(run=launched, read=no_mutmut_read), budget=MutationBudget(FIVE_MINUTES, None),
        )

        assert launched.calls == []
        [estimate] = result["mutation_estimates"]
        assert (estimate["file"], estimate["mutants"], estimate["test_seconds"]) == (path, 0, 0)
        assert estimate["mutant_source"] == "no function overlaps the changed lines"

    def test_reuses_unused_mutation_run_time_when_admitting_the_next_import_root(self, tmp_path, monkeypatch):
        changed = {}
        for directory in ("alpha", "beta", "gamma"):
            root = tmp_path / directory
            (root / "tests").mkdir(parents=True)
            (root / "price.py").write_text(PRICE_SOURCE)
            (root / "tests/test_price.py").write_text(PATH_LOADED_WEAK_TEST)
            changed[f"{directory}/price.py"] = [(3, 3)]
        elapsed = 0
        clock = SimpleNamespace(monotonic=lambda: elapsed)
        monkeypatch.setattr(mutation_python, "time", clock)
        monkeypatch.setattr(mutation_budget, "time", clock)
        runs = []
        deadlines = []

        def run(command, deadline, cwd, env):
            nonlocal elapsed
            runs.append(Path(cwd).name)
            deadlines.append(deadline)
            elapsed += 6
            return DeadlineResult(killed=False, returncode=0)

        result = measure_python_mutation(
            tmp_path, changed, 50, MutmutTools(run=run, read=no_mutmut_read),
            budget=MutationBudget(30, fixed_python_estimate(4, 5)),
        )

        assert runs == ["alpha", "beta"]
        assert all(deadline <= 30 for deadline in deadlines)
        assert [(entry["file"], entry["ran"]) for entry in result["mutation_estimates"]] == [
            ("alpha/price.py", True), ("beta/price.py", True), ("gamma/price.py", False),
        ]
        assert result["surviving_mutants"] == result["asks"] == []
        assert result["mutants_not_run"] == [{
            "file": "gamma/price.py", "lines": "3-3",
            "label": "mutation: not run, estimate 0.3 min (test time 4.0 s x 5 mutants)",
        }]

    def test_reports_exhausted_budget_when_the_pytest_baseline_times_out(self, tmp_path):
        path = "pkg/price.py"
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        baseline = MutmutTools(run=FakePytestRun(returncode=None, stdout=".", killed=True))
        mutation_calls = FakePytestRun()

        result = measure_python_mutation(
            tree, {path: [(2, 3)]}, time.monotonic() + FIVE_MINUTES,
            MutmutTools(run=mutation_calls, read=no_mutmut_read),
            budget=MutationBudget(FIVE_MINUTES, partial(estimate_python_file, tools=baseline)),
        )

        assert mutation_calls.calls == []
        assert result["surviving_mutants"] == []
        assert result["mutants_not_run"] == [{
            "file": path, "lines": "2-3", "label": "mutation: not run, budget expired while timing the related tests",
        }]
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 1}
        assert result["asks"] == []

    def test_runs_the_admitted_file_when_a_later_baseline_times_out(self, tmp_path, monkeypatch):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE, "tax.py": TAX_SOURCE, "total.py": TAX_SOURCE}, WEAK_TEST)
        elapsed = 0
        clock = SimpleNamespace(monotonic=lambda: elapsed)
        monkeypatch.setattr(mutation_python, "time", clock)
        monkeypatch.setattr(mutation_budget, "time", clock, raising=False)
        started_estimates = []
        mutation_calls = FakePytestRun()

        def estimate(tree, path, ranges, deadline):
            nonlocal elapsed
            started_estimates.append(path)
            if path == "pkg/price.py":
                elapsed = 1
                return MutationEstimate(test_seconds=1, mutants=20, mutant_source="estimated")
            elapsed = deadline
            raise ToolError("baseline tests timed out")

        result = measure_python_mutation(
            tree, {"pkg/total.py": [(2, 2)], "pkg/tax.py": [(2, 2)], "pkg/price.py": [(3, 3)]},
            40, MutmutTools(run=mutation_calls, read=no_mutmut_read),
            budget=MutationBudget(40, estimate),
        )

        assert len(mutation_calls.calls) == 1
        assert started_estimates == ["pkg/price.py", "pkg/tax.py"]
        assert [item["file"] for item in result["surviving_mutants"]] == ["pkg/tax.py"]
        assert result["mutants_not_run"] == [{"file": "pkg/total.py", "lines": "2-2", "label": NO_TIME_TO_ESTIMATE}]

    def test_rejects_an_estimate_when_its_baseline_uses_the_remaining_run_time(self, tmp_path, monkeypatch):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        elapsed = 0
        clock = SimpleNamespace(monotonic=lambda: elapsed)
        monkeypatch.setattr(mutation_python, "time", clock)
        monkeypatch.setattr(mutation_budget, "time", clock, raising=False)
        mutation_calls = FakePytestRun()

        def estimate(tree, path, ranges, deadline):
            nonlocal elapsed
            elapsed = 25
            return MutationEstimate(test_seconds=25, mutants=1, mutant_source="estimated")

        result = measure_python_mutation(
            tree, {"pkg/price.py": [(3, 3)]}, 40, MutmutTools(run=mutation_calls, read=no_mutmut_read),
            budget=MutationBudget(40, estimate),
        )

        assert mutation_calls.calls == []
        assert result["surviving_mutants"] == []
        assert result["mutants_not_run"] == [{
            "file": "pkg/price.py", "lines": "3-3",
            "label": "mutation: not run, estimate 0.4 min (test time 25.0 s x 1 mutants)",
        }]

    def test_fails_an_uncovered_file_without_measuring_test_time_for_it(self, tmp_path):
        tree = unconfigured_tree(tmp_path, {"price-report.py": PRICE_SOURCE})
        fake = FakePytestRun()

        def estimate(tree, path, ranges, deadline):
            return estimate_python_file(tree, path, ranges, deadline, tools=MutmutTools(run=fake))

        result = measure_python_mutation(
            tree, {"pkg/price-report.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES,
            budget=MutationBudget(FIVE_MINUTES, estimate),
        )

        assert fake.calls == []
        assert result["surviving_mutants"] == [uncovered_record("pkg/price-report.py", 2)]

    def test_runs_no_mutmut_when_the_estimate_exceeds_the_budget(self, tmp_path):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        mutmut_calls = FakePytestRun()
        tools = MutmutTools(run=mutmut_calls, read=no_mutmut_read)

        measure_python_mutation(
            str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, tools,
            budget=MutationBudget(FIVE_MINUTES, fixed_python_estimate(6.0, 80)),
        )

        assert mutmut_calls.calls == []

    def test_records_skipped_ranges_quoting_the_estimate_when_it_exceeds_the_budget(self, tmp_path):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)
        tools = MutmutTools(run=FakePytestRun(), read=no_mutmut_read)

        result = measure_python_mutation(
            str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, tools,
            budget=MutationBudget(FIVE_MINUTES, fixed_python_estimate(6.0, 80)),
        )

        assert result["surviving_mutants"] == []
        assert result["mutants_not_run"] == [{
            "file": "pkg/price.py", "lines": "2-3",
            "label": "mutation: not run, estimate 8.0 min (test time 6.0 s x 80 mutants)",
        }]
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 1}

    def test_fails_the_file_and_asks_for_mutmut_when_the_estimate_cannot_start_uv(self, tmp_path):
        tree = write_tree(tmp_path, {"price.py": PRICE_SOURCE}, WEAK_TEST)

        def missing_uv(tree, path, ranges, deadline):
            raise ToolError("'uv' is not installed; run install.sh")

        tools = MutmutTools(run=FakePytestRun(), read=no_mutmut_read)
        result = measure_python_mutation(
            str(tree), {"pkg/price.py": [(2, 3)]}, time.monotonic() + FIVE_MINUTES, tools,
            budget=MutationBudget(FIVE_MINUTES, missing_uv),
        )

        [record] = result["surviving_mutants"]
        assert (record["status"], record["pessimistic"]) == ("mutmut could not run", True)
        [ask] = result["asks"]
        assert (ask["tool"], ask["failed_paths"]) == ("mutmut", ["pkg/price.py"])
