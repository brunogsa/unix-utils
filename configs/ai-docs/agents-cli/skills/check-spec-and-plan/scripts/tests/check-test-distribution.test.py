import importlib.util
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-test-distribution.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT
REAL_PLAN_READER = CLI_SCRIPT.parents[3] / "scripts" / "read-plan-tasks.py"

DISTRIBUTED_TITLE = "should report every test leaf as distributed when its tag names a defined task"
SECOND_TITLE = "should report the diff when a second task reports differences"

TWO_TASKS = "### 1. Wire the gate\n\n### 2. Report the diffs"
ENTRY_HEAD = """\
### UTAC-1: The checker distributes tests
<details>
<summary>Scenario</summary>

- **Given** a plan
- **When** the checker runs
- **Then** it reports gaps

</details>

**Automated tests**

"""
ENTRY_TAIL = (
    "\n\n<details>\n<summary>Proofs</summary>\n\n"
    "- Test output from the plan checker.\n"
    "  - **Planned Evidence Score** - 4/7. Run the checker on a plan.\n"
    "  - **Required Score for category 'Harness, skills & docs'** - 2/7.\n\n</details>\n"
)


def leaf(title, tag):
    return f'  - `it("{title}"); // {tag}`' if tag else f'  - `it("{title}");`'


def criteria(*leaves):
    return ENTRY_HEAD + "- `scripts/tests/check-thing.test.py`\n" + "\n".join(leaves) + ENTRY_TAIL


@pytest.fixture
def checker():
    script_spec = importlib.util.spec_from_file_location("check-test-distribution", SCRIPT)
    assert script_spec is not None and script_spec.loader is not None
    module = importlib.util.module_from_spec(script_spec)
    module.__file__ = str(CLI_SCRIPT)
    script_spec.loader.exec_module(module)
    return module


@pytest.fixture
def run_checker(checker, capsys):
    def run(*args):
        arguments = list(map(str, args))
        status = checker.main(arguments)
        stdout, stderr = capsys.readouterr()
        return subprocess.CompletedProcess(arguments, status, stdout, stderr)

    return run


@pytest.fixture
def run_script(tmp_path, child_process_env):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = child_process_env({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})

    def run(script, plan):
        return subprocess.run([str(script), str(plan)], capture_output=True, text=True, env=env)

    return run


def write_plan(tmp_path, criteria_body, task_body=TWO_TASKS):
    path = tmp_path / "plan.md"
    path.write_text(
        f"# Plan: fixture\n\n## Testable Acceptance Criteria\n\n{criteria_body}\n"
        f"# Appendix\n\n## Task Breakdown\n\n{task_body}\n"
    )
    return path


def test_should_pass_when_every_test_leaf_carries_a_tag_naming_a_defined_task(tmp_path, run_script):
    plan = write_plan(tmp_path, criteria(leaf(DISTRIBUTED_TITLE, "T1"), leaf(SECOND_TITLE, "T2")))

    result = run_script(CLI_SCRIPT, plan)

    assert result.returncode == 0, result.stderr
    assert "2 test leaves" in result.stdout


def test_should_fail_naming_a_test_leaf_whose_task_tag_names_no_task_the_task_breakdown_defines(tmp_path, run_checker):
    plan = write_plan(tmp_path, criteria(leaf(DISTRIBUTED_TITLE, "T1"), leaf(SECOND_TITLE, "T9")))

    result = run_checker(plan)

    assert result.returncode == 1
    heading, *details = result.stderr.splitlines()
    assert heading == "FAIL: test leaves tagged with a task the Task Breakdown never defines:"
    assert any(f"T9: {SECOND_TITLE}" in line for line in details)
    assert DISTRIBUTED_TITLE not in result.stderr


def test_should_fail_naming_a_test_leaf_that_carries_no_task_tag(tmp_path, run_checker):
    plan = write_plan(tmp_path, criteria(leaf(DISTRIBUTED_TITLE, "T1"), leaf(SECOND_TITLE, "")))

    result = run_checker(plan)

    assert result.returncode == 1
    assert SECOND_TITLE in result.stderr


def test_should_pass_a_tag_naming_an_early_task_of_a_very_long_task_breakdown(tmp_path, run_checker):
    long_breakdown = "\n\n".join(f"### {i}. Ship rollout slice {i}" for i in range(1, 50001))
    plan = write_plan(tmp_path, criteria(leaf(DISTRIBUTED_TITLE, "T1")), long_breakdown)

    assert run_checker(plan).returncode == 0


def test_should_fail_when_the_plan_has_no_task_headings(tmp_path, run_checker):
    plan = write_plan(tmp_path, criteria(leaf(DISTRIBUTED_TITLE, "T1")), "No tasks yet.")

    result = run_checker(plan)

    assert result.returncode == 1
    assert "task headings" in result.stderr


def test_should_exit_two_when_the_plan_file_is_missing(tmp_path, run_checker):
    assert run_checker(tmp_path / "absent.md").returncode == 2


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_should_print_usage_and_exit_successfully_when_help_is_requested(run_checker, flag):
    result = run_checker(flag)

    assert result.returncode == 0
    assert result.stdout.splitlines()[0] == "Usage: check-test-distribution.py <plan-path>"
    assert not result.stderr


def build_stub_tree(tmp_path, design_tests_status, executable=True):
    tree = tmp_path / "stub-tree"
    script_dir = tree / "skills" / "check-spec-and-plan" / "scripts"
    script_dir.mkdir(parents=True)
    (tree / "scripts").mkdir()
    shutil.copy2(CLI_SCRIPT, script_dir)
    shutil.copy2(CLI_SCRIPT.with_name("document_checks.py"), script_dir)
    status_file = tree / "design-tests-status"
    status_file.write_text(f"{design_tests_status}\n")
    stub = tree / "scripts" / "read-plan-tasks.py"
    stub.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\n"
        "if sys.argv[1:2] == ['design-tests']:\n"
        "    print('STUB-EXTRACTOR-DIAGNOSTIC', file=sys.stderr)\n"
        f"    sys.exit(int(open({str(status_file)!r}).read()))\n"
        f"os.execv({str(REAL_PLAN_READER)!r}, [{str(REAL_PLAN_READER)!r}, *sys.argv[1:]])\n"
    )
    stub.chmod(0o755 if executable else 0o644)
    return script_dir / CLI_SCRIPT.name


def test_should_keep_the_extractors_status_and_diagnostic_when_it_fails(tmp_path, run_script):
    script = build_stub_tree(tmp_path, 2)

    result = run_script(script, write_plan(tmp_path, criteria(leaf(DISTRIBUTED_TITLE, "T1"))))

    assert result.returncode == 2
    assert "STUB-EXTRACTOR-DIAGNOSTIC" in result.stderr


def test_should_exit_two_when_the_extractor_cannot_be_executed(tmp_path, run_script):
    script = build_stub_tree(tmp_path, 1, executable=False)

    result = run_script(script, write_plan(tmp_path, criteria(leaf(DISTRIBUTED_TITLE, "T1"))))

    assert result.returncode == 2
    assert "read-plan-tasks.py" in result.stderr


def test_should_report_the_signal_as_an_exit_status_when_the_extractor_is_terminated(
    tmp_path, checker, run_checker, monkeypatch
):
    extractor = tmp_path / "read-plan-tasks.py"
    extractor.write_text(f"#!{sys.executable}\nimport os, signal\nos.kill(os.getpid(), signal.SIGTERM)\n")
    extractor.chmod(0o755)
    monkeypatch.setattr(checker, "PLAN_READER", extractor)
    plan = write_plan(tmp_path, criteria(leaf(DISTRIBUTED_TITLE, "T1")))

    result = run_checker(plan)

    assert result.returncode == 128 + signal.SIGTERM
