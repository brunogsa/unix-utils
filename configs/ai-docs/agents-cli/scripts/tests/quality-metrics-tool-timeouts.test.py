"""Every global tool run is bounded by the timeout policy, not
only the per-file function tool.

A hang is simulated by the command runner itself: a run with no
timeout would hang for real, so it fails the test; a run with
one raises the timeout at once. Only the static tool runs are
checked against a real hanging stub, under a half-second
timeout, because they reach the runner through their own
import of it.
"""

import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    SCRIPTS_DIR,
    commit_all,
    install_stub_tool,
    make_repo,
)

sys.path.insert(0, str(SCRIPTS_DIR))
import quality_metrics.measuring as measuring
from quality_metrics import declaration as declaring
from quality_metrics import (
    dependency_cruiser, duplication, size, tools, unused_code,
)
from quality_metrics.failures import TimeoutPolicy
from quality_metrics.functions import FunctionToolError
from quality_metrics.touched import Target

PYTHON_DECLARATION = """\
excluded_paths: []
ignored_extensions: [.md]
per_unit: []
languages:
  python:
    extensions: [.py]
    metrics: [size, code_duplication]
"""

CART_PYTHON = (
    "def apply_discount(total, rate):\n"
    "    return total - total * rate\n"
)

REAL_RUN_COMMAND = tools.run_command


def hang_every_tool_but_git(monkeypatch):
    """Make each non-git tool run end in a timeout, and fail any
    run that carries no timeout (it would hang for real).

    Returns the list of commands that ran.
    """
    ran = []

    def run_command(command, *args, timeout=None, **options):
        if command[0] == "git":
            return REAL_RUN_COMMAND(command, *args, timeout=timeout, **options)
        ran.append(command[0])
        assert timeout is not None, f"{command[0]} ran with no timeout"
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(tools, "run_command", run_command)
    return ran


def immediate_policy():
    return TimeoutPolicy(timeout_seconds=0.3, headroom_is_go=lambda: True)


@pytest.mark.parametrize(
    "language, file_name, tool",
    [("python", "cart.py", "lizard"), ("bash", "cart.sh", "shellmetrics")],
)
def test_should_apply_the_timeout_policy_to_size_code_line_count_and_bash_file_lloc_when_the_tool_hangs(
    tmp_path, monkeypatch, language, file_name, tool
):
    source = tmp_path / file_name
    source.write_text(CART_PYTHON)
    ran = hang_every_tool_but_git(monkeypatch)
    target = Target(source, language, None, tool_policy=immediate_policy())

    with pytest.raises(FunctionToolError) as error:
        size._count_code_lines(target)

    assert error.value.tool == tool
    assert ran == [tool, tool]


def declaration_in(tmp_path):
    path = tmp_path / "declaration.yaml"
    path.write_text(PYTHON_DECLARATION)
    return declaring.load_declaration(path)


def test_should_apply_the_timeout_policy_to_the_duplication_tool_run_when_the_tool_hangs(
    tmp_path, monkeypatch
):
    repo = make_repo(
        tmp_path, {"src/cart.py": CART_PYTHON, "src/peer.py": CART_PYTHON}
    )
    ran = hang_every_tool_but_git(monkeypatch)
    monkeypatch.chdir(repo)
    target = Target(
        repo / "src/cart.py", "python", None,
        repo_path="src/cart.py", tool_policy=immediate_policy(),
    )

    with pytest.raises(FunctionToolError) as error:
        duplication.measure(
            target, ["code_duplication"], declaration_in(tmp_path)
        )

    assert error.value.tool == "jscpd"
    assert ran == ["jscpd", "jscpd"]


def test_should_apply_the_timeout_policy_to_resolved_since_base_side_run_when_the_tool_hangs(
    tmp_path, monkeypatch
):
    repo = make_repo(tmp_path, {"src/cart.py": CART_PYTHON})
    (repo / "src/cart.py").unlink()
    commit_all(repo, "remove cart")
    ran = hang_every_tool_but_git(monkeypatch)
    monkeypatch.chdir(repo)

    with pytest.raises(FunctionToolError) as error:
        measuring.resolved_since(
            declaration_in(tmp_path), declaring.BATCH_END_MODE,
            "HEAD~1...HEAD", immediate_policy(),
        )

    assert error.value.tool == "lizard"
    assert "ran past 0.3s on both attempts" in str(error.value)
    assert ran == ["lizard", "lizard"]


HANGING_TOOL_STUB = "#!/bin/sh\nsleep 30\n"
SHORT_TIMEOUT_SECONDS = 0.5

# Well under the stub's 30 seconds, so a pass proves the run
# was cut short rather than waited out.
CUT_SHORT_SECONDS = 10


def find_dependency_problems(tree):
    return dependency_cruiser.find_with_dependency_cruiser(tree, [], None)


def find_unused_imports(tree):
    return unused_code._ruff_findings(tree / "cart.py")


@pytest.mark.parametrize("tool, run_tool", [
    ("depcruise", find_dependency_problems),
    ("uvx", find_unused_imports),
])
def test_should_fail_a_static_tool_run_that_hangs_past_the_static_timeout_instead_of_waiting_on_it(
    tmp_path, monkeypatch, tool, run_tool
):
    (tmp_path / "cart.py").write_text(CART_PYTHON)
    install_stub_tool(tmp_path, monkeypatch, tool, HANGING_TOOL_STUB)
    monkeypatch.setattr(tools, "STATIC_TOOL_TIMEOUT_SECONDS", SHORT_TIMEOUT_SECONDS)
    started = time.monotonic()

    with pytest.raises(tools.ToolError) as error:
        run_tool(tmp_path)

    assert "timed out" in str(error.value)
    assert time.monotonic() - started < CUT_SHORT_SECONDS
