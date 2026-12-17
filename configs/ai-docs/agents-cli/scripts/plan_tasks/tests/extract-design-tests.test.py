import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_tasks_cli_support as support

SCENARIO = """\
<details>
<summary>Scenario</summary>

- **Given** a batch
- **When** the operator exports
- **Then** the file streams

</details>
"""
PROOFS = "**Proofs**\n\n- The tests above (step 4 of 7): the use case is called directly.\n"

PERSIST_TITLE = "should persist the agreement when the payload validates"
DLQ_TITLE = "should DLQ the message when the downstream returns 5xx"
CONFLICT_TITLE = "should report the lines conflict when repeated lines differ"


def entry(heading, *file_trees):
    trees = "\n\n".join(file_trees)
    return f"### {heading}\n{SCENARIO}\n**Automated tests**\n\n{trees}\n\n{PROOFS}"


def file_tree(file, *leaves):
    lines = "\n".join(f"  - `it(\"{title}\");{tag}`" for title, tag in leaves)
    return f"- `{file}`\n{lines}"


def write_plan(tmp_path, *entries):
    path = tmp_path / "plan.md"
    path.write_text("# Plan\n\n## Testable Acceptance Criteria\n\n" + "\n".join(entries), encoding="utf-8")
    return path


@pytest.fixture
def extract_design_tests(monkeypatch, capsys):
    script = support.SCRIPTS_DIR / "extract-design-tests.py"
    spec = importlib.util.spec_from_file_location("extract-design-tests", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(support.CHECKOUT_SCRIPTS / script.name)
    monkeypatch.setitem(sys.modules, spec.name, module)
    with monkeypatch.context() as imports:
        imports.syspath_prepend(str(support.CHECKOUT_SCRIPTS))
        spec.loader.exec_module(module)

    def run(*args):
        arguments = list(map(str, args))
        status = module.main(arguments)
        output = capsys.readouterr()
        return subprocess.CompletedProcess(arguments, status, output.out, output.err)

    return run


class TestReadLeaves:
    def test_should_read_each_test_leafs_title_file_criterion_id_and_task_tag_from_the_automated_tests_trees_in_document_order(
        self, tmp_path, extract_design_tests
    ):
        plan = write_plan(
            tmp_path,
            entry(
                "UTAC-1: Agreements persist",
                file_tree("src/sync.test.ts", (PERSIST_TITLE, " // T3"), (CONFLICT_TITLE, " // T4")),
            ),
            entry("DTAC-2: Failures reach the DLQ", file_tree("src/dlq.test.ts", (DLQ_TITLE, " // T12"))),
        )

        result = extract_design_tests(plan)

        assert result.stdout == (
            f"{PERSIST_TITLE}\tsrc/sync.test.ts\tUTAC-1\tT3\n"
            f"{CONFLICT_TITLE}\tsrc/sync.test.ts\tUTAC-1\tT4\n"
            f"{DLQ_TITLE}\tsrc/dlq.test.ts\tDTAC-2\tT12\n"
        )
        assert result.returncode == 0

    def test_should_fail_naming_a_test_leaf_that_carries_no_task_tag(self, tmp_path, extract_design_tests):
        plan = write_plan(
            tmp_path,
            entry("UTAC-1: Agreements persist", file_tree("src/sync.test.ts", (PERSIST_TITLE, ""))),
        )
        result = extract_design_tests(plan)

        assert result.returncode == 1
        assert f'"{PERSIST_TITLE}"' in result.stderr
        assert "src/sync.test.ts" in result.stderr
        assert "UTAC-1" in result.stderr
        assert "task tag" in result.stderr

    def test_should_fail_when_no_criterion_entry_lists_a_test_leaf(self, tmp_path, extract_design_tests):
        result = extract_design_tests(write_plan(tmp_path, "### UTAC-1: Nothing listed\n"))

        assert result.returncode == 1
        assert "no test leaf" in result.stderr


class TestUsage:
    def test_should_exit_2_when_the_plan_file_is_missing(self, tmp_path):
        result = support.run_cli(tmp_path, "extract-design-tests.py", tmp_path / "absent.md")

        assert result.returncode == 2

    def test_should_exit_2_when_given_no_plan_path(self, extract_design_tests):
        assert extract_design_tests().returncode == 2

    def test_should_print_help_on_the_help_flag(self, extract_design_tests):
        result = extract_design_tests("--help")

        assert result.returncode == 0
        assert "Automated tests" in result.stdout
