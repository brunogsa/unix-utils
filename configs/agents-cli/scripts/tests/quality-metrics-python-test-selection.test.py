import json
import shutil
import sys
import time
from configparser import ConfigParser
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent
sys.path.insert(0, str(SCRIPTS))

from quality_metrics import mutation_python, python_test_selection
from quality_metrics.mutation_budget import MutationBudget
from quality_metrics.mutation_python import MutmutTools, measure_python_mutation, run_mutmut_batch
from quality_metrics.mutation_workload import MUTMUT_COMMAND, MUTMUT_READBACK
from quality_metrics.python_test_selection import ImportedFile, copy_into_mutants, imported_file

CHECKOUT_SCRIPTS = python_test_selection.checkout_scripts_dir()
CHECKOUT_PYTEST_CONFIG = CHECKOUT_SCRIPTS.parents[2] / "pytest.ini"


@pytest.mark.parametrize("script, accepted, rejected", [
    pytest.param(
        "pin-pr-snapshot.py",
        'runpy.run_path("pin-pr-snapshot.py", run_name="pin-pr-snapshot")',
        [
            'runpy.run_path("pin-pr-snapshot.py", run_name="pin_pr_snapshot")',
            'subprocess.run(["pin-pr-snapshot.py", "pin-pr-snapshot"])',
        ],
        id="canonical runpy name",
    ),
    pytest.param(
        "collect-ci-evidence.py",
        'importlib.util.spec_from_file_location("collect-ci-evidence", SCRIPT)',
        ['importlib.util.spec_from_file_location("ci_evidence", "collect-ci-evidence.py")'],
        id="canonical importlib name",
    ),
    pytest.param(
        "metrics/measuring.py",
        "from metrics import (\n    other, measuring as reader,\n)\n",
        ["from other import measuring\n", "from metrics import other\nmeasuring = None\n"],
        id="grouped import from the owning package",
    ),
])
def test_selects_only_tests_that_load_the_module_at_its_mutation_import_root(script, accepted, rejected):
    selected = "tools/tests/selected.test.py"
    test_texts = {f"tools/tests/rejected_{index}.test.py": source for index, source in enumerate(rejected)}
    test_texts[selected] = accepted

    assert imported_file(f"tools/{script}", test_texts) == ImportedFile(Path("tools"), [selected])


@pytest.mark.parametrize(("source", "broken_test"), [
    pytest.param(
        "tools/metrics/measure.py",
        "from metrics import measure\nparameters = (",
        id="incomplete package import suite",
    ),
    pytest.param(
        "tools/measure-files.py",
        'runpy.run_path("measure-files.py", run_name="measure-files"',
        id="incomplete script loader suite",
    ),
])
def test_does_not_select_an_unparseable_suite_as_mutation_evidence(source, broken_test):
    assert imported_file(source, {"tools/tests/test_measure.py": broken_test}) is None


def test_does_not_select_a_source_whose_name_cannot_be_loaded_as_a_module():
    assert imported_file("tools/measure.files.py", {"tools/tests/test_measure.py": "import measure.files"}) is None


def test_finds_checkout_assets_when_loaded_from_a_mutation_copy(tmp_path, monkeypatch):
    mirrored_source = tmp_path / "mutants" / "quality_metrics" / "python_test_selection.py"
    monkeypatch.setattr(python_test_selection, "__file__", str(mirrored_source))

    assert python_test_selection.checkout_scripts_dir() == tmp_path


def test_finds_checkout_assets_when_loaded_from_the_original_scripts_folder(tmp_path, monkeypatch):
    scripts = tmp_path / "scripts"
    source = scripts / "quality_metrics" / "python_test_selection.py"
    monkeypatch.setattr(python_test_selection, "__file__", str(source))

    assert python_test_selection.checkout_scripts_dir() == scripts


@pytest.mark.parametrize(("source", "suite"), [
    ("valid/invalid-dir/probe.py", "# valid.invalid-dir.probe"),
    ("probe.py", "import probe_support"),
    ("measure-files.py", "runpy.run_path('measure-files.py', run_name=chosen_name)"),
])
def test_rejects_invalid_import_paths_unrelated_names_and_dynamic_script_names(source, suite):
    assert imported_file(source, {"tests/test_probe.py": suite}) is None


def test_selects_a_member_imported_from_a_nested_package():
    tests = {"tests/test_probe.py": "from instruments.readers import probe"}

    assert imported_file("instruments/readers/probe.py", tests) == ImportedFile(
        Path(), list(tests),
    )


def test_leaves_a_hyphenated_script_with_only_subprocess_tests_uncovered(tmp_path):
    path = "pin-pr-snapshot.py"
    (tmp_path / path).write_text("def snapshot():\n    return 1\n")
    (tmp_path / "subprocess.test.py").write_text('subprocess.run(["pin-pr-snapshot.py", "pin-pr-snapshot"])')

    result = measure_python_mutation(tmp_path, {path: [(2, 2)]}, time.monotonic() + 30)

    assert result["asks"] == []
    assert result["mutation_summary"] == {"killed": 0, "survived": 1, "not_run_ranges": 0}
    assert [(item["file"], item["line"], item["status"]) for item in result["surviving_mutants"]] == [
        (path, 2, "no coverage"),
    ]


def test_real_mutmut_kills_a_changed_line_mutant_in_the_pinned_snapshot_script(tmp_path):
    scripts = tmp_path / "tools"
    tests = scripts / "tests"
    tests.mkdir(parents=True)
    script_name = "pin-pr-snapshot.py"
    script = CHECKOUT_SCRIPTS / script_name
    shutil.copyfile(CHECKOUT_PYTEST_CONFIG, tmp_path / "pytest.ini")
    shutil.copyfile(script, scripts / script_name)
    shutil.copytree(
        CHECKOUT_SCRIPTS / "review-diff",
        scripts / "review-diff",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copyfile(CHECKOUT_SCRIPTS / "tests" / "pin-pr-snapshot.test.py", tests / "pin-pr-snapshot.test.py")
    changed_line = script.read_text().splitlines().index("    if expected != actual:") + 1

    timeout_seconds = 60
    result = measure_python_mutation(
        tmp_path,
        {f"tools/{script_name}": [(changed_line, changed_line)]},
        time.monotonic() + timeout_seconds,
        budget=MutationBudget(timeout_seconds, None),
    )

    assert result["asks"] == []
    assert result["mutation_summary"] == {"killed": 1, "survived": 0, "not_run_ranges": 0}


def test_mirrors_siblings_when_the_checkout_path_is_relative(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = Path("pkg/main.py")
    source.parent.mkdir()
    source.write_text("import helper\n")
    helper = Path("helper.py")
    helper.write_text("VALUE = 1\n")

    copy_into_mutants(Path("."), [str(source)])

    assert (Path("mutants") / helper).samefile(helper)


def test_copied_package_preserves_links_to_shared_and_mutated_dependencies(tmp_path):
    hooks = tmp_path / "hooks"
    library = hooks / "lib"
    library.mkdir(parents=True)
    (hooks / "check.py").write_text("from lib import config\n")
    (library / "shell.py").write_text("DIALECT = 'bash'\n")
    shared = tmp_path / "shared_config.py"
    shared.write_text("ENABLED = True\n")
    original_link = library / "config.py"
    original_link.symlink_to("../../shared_config.py")
    (library / "shell_alias.py").symlink_to("shell.py")

    copy_into_mutants(hooks, ["check.py", "lib/shell.py"])

    copied_library = hooks / "mutants" / "lib"
    assert (copied_library / "config.py").exists()
    assert (copied_library / "config.py").samefile(shared)
    assert (copied_library / "shell_alias.py").samefile(copied_library / "shell.py")
    assert not (copied_library / "shell.py").samefile(library / "shell.py")
    assert original_link.readlink() == Path("../../shared_config.py")


def test_leaves_unselected_root_tests_for_mutmut_to_copy(tmp_path):
    source = tmp_path / "pkg" / "main.py"
    source.parent.mkdir()
    source.write_text("VALUE = 4\n")
    (tmp_path / "test_unused.py").write_text("def test_unused(): pass\n")
    (tmp_path / "test_fixture.json").write_text("{}")

    copy_into_mutants(tmp_path, ["pkg/main.py"])

    mirror = tmp_path / "mutants"
    assert not (mirror / "test_unused.py").exists()
    assert not (mirror / "test_unused.py").is_symlink()
    assert (mirror / "test_fixture.json").samefile(tmp_path / "test_fixture.json")


def test_selected_directory_link_still_points_to_the_shared_directory_outside_checkout(tmp_path):
    checkout = tmp_path / "checkout"
    shared = tmp_path / "shared"
    checkout.mkdir()
    shared.mkdir()
    (shared / "probe.py").write_text("VALUE = 4\n")
    (checkout / "shared").mkdir()
    (checkout / "link").symlink_to("../shared", target_is_directory=True)

    copy_into_mutants(checkout, ["link/probe.py"])

    copied_link = checkout / "mutants" / "link"
    assert copied_link.is_symlink()
    assert copied_link.samefile(shared)
    assert (checkout / "link").readlink() == Path("../shared")


def test_selected_nested_test_copies_the_entire_test_tree_and_dereferences_file_links(tmp_path):
    tests = tmp_path / "tests"
    (tests / "unit").mkdir(parents=True)
    (tests / "suite_support.py").write_text("VALUE = 4\n")
    (tests / "unit" / "test_probe.py").write_text("from suite_support import VALUE\n")
    (tests / "unit" / "fixture.py").symlink_to("../suite_support.py")

    copy_into_mutants(tmp_path, ["tests/unit/test_probe.py"])

    copied_tests = tmp_path / "mutants" / "tests"
    for relative in ("suite_support.py", "unit/test_probe.py", "unit/fixture.py"):
        copied = copied_tests / relative
        assert copied.read_bytes() == (tests / relative).read_bytes()
        assert not copied.is_symlink()
        assert not copied.samefile(tests / relative)


def test_selected_root_test_link_is_copied_as_an_independent_file(tmp_path):
    original = tmp_path / "shared_test.py"
    original.write_text("def test_probe(): pass\n")
    source = tmp_path / "test_probe.py"
    source.symlink_to(original.name)

    copy_into_mutants(tmp_path, [source.name])

    copied = tmp_path / "mutants" / source.name
    assert copied.read_bytes() == original.read_bytes()
    assert not copied.is_symlink()
    assert not copied.samefile(original)


def test_mirroring_preserves_existing_regular_files_and_dangling_links(tmp_path):
    source = tmp_path / "pkg" / "main.py"
    source.parent.mkdir()
    source.write_text("VALUE = 4\n")
    (tmp_path / "config.txt").write_text("original")
    (tmp_path / "extra.txt").write_text("original")
    mirror = tmp_path / "mutants"
    mirror.mkdir()
    (mirror / "config.txt").write_text("prepared")
    (mirror / "extra.txt").symlink_to("missing.txt")

    copy_into_mutants(tmp_path, ["pkg/main.py"])

    assert (mirror / "config.txt").read_text() == "prepared"
    assert (mirror / "extra.txt").readlink() == Path("missing.txt")


@pytest.mark.parametrize("selected_path", [
    pytest.param("tax.py", id="file"),
    pytest.param("billing/tax.py", id="directory"),
    pytest.param("billing/local/tax.py", id="ancestor"),
])
def test_later_mutation_isolates_a_previously_mirrored_source(tmp_path, selected_path):
    (tmp_path / "price.py").write_text("PRICE = 100\n")
    source = tmp_path / selected_path
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("RATE = 7\n")
    support = tmp_path / "config.txt"
    support.write_text("currency=BRL\n")
    mirror = tmp_path / "mutants"
    copied = mirror / selected_path

    copy_into_mutants(tmp_path, ["price.py"])
    assert copied.samefile(source)
    assert (mirror / support.name).is_symlink()

    try:
        copy_into_mutants(tmp_path, [selected_path])
    except shutil.Error as error:
        raise AssertionError(f"Could not isolate the newly selected source: {error}") from error

    assert copied.read_text() == "RATE = 7\n"
    assert not copied.samefile(source)
    copied.write_text("RATE = 8\n")
    assert source.read_text() == "RATE = 7\n"
    assert (mirror / support.name).is_symlink()
    assert (mirror / support.name).samefile(support)


def test_refuses_to_copy_into_a_linked_mutation_workspace(tmp_path):
    source = tmp_path / "price.py"
    source.write_text("PRICE = 100\n")
    destination = tmp_path / "other-workspace"
    destination.mkdir()
    mirror = tmp_path / "mutants"
    mirror.symlink_to(destination, target_is_directory=True)

    with pytest.raises(NotADirectoryError) as error:
        copy_into_mutants(tmp_path, [source.name])

    assert error.value.args == (mirror,)
    assert mirror.readlink() == destination
    assert not list(destination.iterdir())


def test_refuses_to_copy_a_source_file_into_an_existing_directory(tmp_path):
    source = tmp_path / "price.py"
    source.write_text("PRICE = 100\n")
    destination = tmp_path / "mutants" / source.name
    destination.mkdir(parents=True)
    existing = destination / "notes.txt"
    existing.write_text("keep this file\n")

    with pytest.raises(IsADirectoryError) as error:
        copy_into_mutants(tmp_path, [source.name])

    assert error.value.args == (destination,)
    assert list(destination.iterdir()) == [existing]
    assert existing.read_text() == "keep this file\n"


def test_mirroring_preserves_the_link_to_a_shared_pytest_configuration(tmp_path):
    source = tmp_path / "pkg" / "main.py"
    source.parent.mkdir()
    source.write_text("VALUE = 4\n")
    (tmp_path / "shared_conf.py").write_text("VALUE = 4\n")
    (tmp_path / "conftest.py").symlink_to("shared_conf.py")

    copy_into_mutants(tmp_path, ["pkg/main.py"])

    config = tmp_path / "mutants" / "conftest.py"
    assert config.readlink() == Path("shared_conf.py")
    assert config.samefile(tmp_path / "shared_conf.py")


def linked_fixture_tree(tmp_path):
    shutil.copyfile(CHECKOUT_PYTEST_CONFIG, tmp_path / "pytest.ini")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tmp_path / "probe.py").write_text("def next_probe(number):\n    return number + 3\n")
    companion = tmp_path / "companion.py"
    companion.write_text("SAMPLE = 4\n")
    linked_fixture = tests / "companion.py"
    linked_fixture.symlink_to("../companion.py")
    (tests / "test_probe.py").write_text(
        "from pathlib import Path\n"
        "import runpy\n"
        "from probe import next_probe\n"
        "\ndef test_reports_the_next_probe():\n"
        "    sample = runpy.run_path(str(Path(__file__).with_name('companion.py')))['SAMPLE']\n"
        "    assert next_probe(sample) == 7\n"
    )

    return tmp_path


def test_mutmut_kills_a_mutant_when_the_test_suite_contains_a_linked_fixture(tmp_path):
    root = linked_fixture_tree(tmp_path)
    with mutation_python._run_only_mutmut_config(root, ["probe.py"], ["tests/test_probe.py"]):
        batch = run_mutmut_batch(str(root), "probe.py", [(2, 2)], time.monotonic() + 30)

    assert batch.killed == 2
    assert batch.survivors == batch.not_run == []
    assert not batch.is_deadline_hit
    assert (root / "tests/companion.py").readlink() == Path("../companion.py")
    assert (root / "companion.py").read_text() == "SAMPLE = 4\n"


def conftest_tree(tmp_path):
    shutil.copyfile(CHECKOUT_PYTEST_CONFIG, tmp_path / "pytest.ini")
    scripts = tmp_path / "probes"
    scripts.mkdir()
    (scripts / "conftest.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parent))\n"
    )
    (scripts / "probe.py").write_text("def next_probe(number):\n    return number + 3\n")
    (scripts / "test_probe.py").write_text(
        "from probe import next_probe\n\n"
        "def test_reports_the_next_probe():\n    assert next_probe(4) == 7\n"
    )

    return scripts


def test_pytest_import_setup_can_find_the_mutated_probe(tmp_path):
    root = conftest_tree(tmp_path)
    with mutation_python._run_only_mutmut_config(root, ["probe.py"], ["test_probe.py"]):
        batch = run_mutmut_batch(str(root), "probe.py", [(2, 2)], time.monotonic() + 60)

    assert batch.killed == 2
    assert batch.survivors == batch.not_run == []
    assert not batch.is_deadline_hit


@pytest.mark.parametrize("build_tree, test_path, support_path", [
    (linked_fixture_tree, "tests/test_probe.py", "tests/companion.py"),
    (conftest_tree, "test_probe.py", "conftest.py"),
])
def test_collector_mirrors_test_support_at_the_selected_import_root(tmp_path, build_tree, test_path, support_path):
    root = build_tree(tmp_path)
    source = (root / "probe.py").relative_to(tmp_path).as_posix()

    class VerifiedLaunch(Exception):
        pass

    def combined(command, deadline, cwd, env):
        assert Path(cwd) == root
        config = ConfigParser()
        config.read(root / "setup.cfg")
        assert config.get("mutmut", "source_paths").split() == ["probe.py"]
        assert config.get("mutmut", "pytest_add_cli_args_test_selection").split() == [test_path]
        assert config.get("mutmut", "pytest_add_cli_args").split() == ["-n", "0"]
        for relative in ("probe.py", test_path, support_path):
            original = root / relative
            mirrored = root / "mutants" / relative
            assert mirrored.read_text() == original.read_text()
            assert not mirrored.samefile(original)
        args = command[len(MUTMUT_COMMAND) - 1:]
        assert args[:3] == ["python", str(MUTMUT_READBACK), "--run"]
        assert json.loads(args[3]) == ["probe.x_next_probe__mutmut_*"]
        assert args[4] == "probe.py"
        assert json.loads(args[5]) == ["x_next_probe"]
        raise VerifiedLaunch

    def unexpected_launch(*args):
        pytest.fail("a single source should use combined mutation and readback")

    tools = MutmutTools(run=unexpected_launch, read=unexpected_launch, combine=combined)
    with pytest.raises(VerifiedLaunch):
        measure_python_mutation(tmp_path, {source: [(2, 2)]}, time.monotonic() + 30, tools)

    assert not (root / "setup.cfg").exists()
