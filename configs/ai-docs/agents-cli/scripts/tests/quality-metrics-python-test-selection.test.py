import shutil
import sys
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent
sys.path.insert(0, str(SCRIPTS))

from quality_metrics.mutation_python import measure_python_mutation
from quality_metrics.python_test_selection import ImportedFile, copy_into_mutants, imported_file


def test_selects_the_test_loading_a_hyphenated_script_with_its_canonical_module_name():
    test_texts = {
        "tools/tests/canonical.test.py": '''runpy.run_path("pin-pr-snapshot.py", run_name="pin-pr-snapshot")''',
        "tools/tests/aliased.test.py": '''runpy.run_path("pin-pr-snapshot.py", run_name="pin_pr_snapshot")''',
        "tools/tests/subprocess.test.py": '''subprocess.run(["pin-pr-snapshot.py", "pin-pr-snapshot"])''',
    }

    assert imported_file("tools/pin-pr-snapshot.py", test_texts) == ImportedFile(
        Path("tools"), ["tools/tests/canonical.test.py"],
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


def test_selects_a_path_loaded_script_by_its_canonical_import_name():
    test_texts = {
        "tools/tests/collect.test.py": '''importlib.util.spec_from_file_location("collect-ci-evidence", SCRIPT)''',
        "tools/tests/alias.test.py": '''importlib.util.spec_from_file_location("ci_evidence", "collect-ci-evidence.py")''',
    }

    assert imported_file("tools/collect-ci-evidence.py", test_texts) == ImportedFile(
        Path("tools"), ["tools/tests/collect.test.py"],
    )


def test_selects_the_test_that_imports_the_module_from_its_package():
    test_texts = {
        "tools/tests/grouped.test.py": "from metrics import (\n    other, measuring as reader,\n)\n",
        "tools/tests/other.test.py": "from other import measuring\n",
        "tools/tests/mentioned.test.py": "from metrics import other\nmeasuring = None\n",
    }

    assert imported_file("tools/metrics/measuring.py", test_texts) == ImportedFile(
        Path("tools"), ["tools/tests/grouped.test.py"],
    )


def test_real_mutmut_kills_a_changed_line_mutant_in_the_pinned_snapshot_script(tmp_path):
    scripts = tmp_path / "tools"
    tests = scripts / "tests"
    tests.mkdir(parents=True)
    script_name = "pin-pr-snapshot.py"
    script = SCRIPTS / script_name
    shutil.copyfile(SCRIPTS.parents[3] / "pytest.ini", tmp_path / "pytest.ini")
    shutil.copyfile(script, scripts / script_name)
    shutil.copytree(SCRIPTS / "review-diff", scripts / "review-diff", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(TESTS / "pin-pr-snapshot.test.py", tests / "pin-pr-snapshot.test.py")
    changed_line = script.read_text().splitlines().index("    if expected != actual:") + 1

    result = measure_python_mutation(
        tmp_path, {f"tools/{script_name}": [(changed_line, changed_line)]}, time.monotonic() + 60,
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
