import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


AGENTS_CLI = Path(__file__).resolve().parents[1]
PERFORMANCE = "harness-perf-check"


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    root = tmp_path / "checkout" / "configs" / "agents-cli"
    root.mkdir(parents=True)
    for name in ("lib", "scripts", "tools"):
        (root / name).symlink_to(AGENTS_CLI / name)
    home = tmp_path / ".claude"
    monkeypatch.setenv("HOME", str(tmp_path))
    home.mkdir()
    (home / "scripts").symlink_to(root / "scripts")
    (home / "tools").symlink_to(root / "tools")
    return root


def script_locations(checkout, skill):
    source = AGENTS_CLI / "skills" / skill / "scripts"
    direct = checkout / "skills" / skill / "scripts"
    nested = direct / "snapshot"
    for folder in (direct, nested):
        folder.mkdir(parents=True)
        for script in source.glob("*.py"):
            shutil.copy2(script, folder)
        if skill == PERFORMANCE:
            shutil.copytree(source / "perf_check", folder / "perf_check", ignore=shutil.ignore_patterns("__pycache__"))
    return direct, nested


def run_script(folder, *arguments):
    return subprocess.run(
        [sys.executable, "-E", *arguments], cwd=folder,
        text=True, capture_output=True, timeout=15,
    )


def dependency_layouts(checkout, skill, dependencies):
    direct, nested = script_locations(checkout, skill)
    for dependency in dependencies.values():
        competing = checkout / "skills" / dependency
        competing.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(checkout / dependency, competing)
    yield direct
    yield nested
    for dependency in dependencies.values():
        (checkout / "skills" / dependency).unlink()
    yield nested


def observe_imports(folder, dependencies, *arguments):
    (folder / "origins.json").unlink(missing_ok=True)
    observer = """
import atexit
import json
from pathlib import Path
import runpy
import sys

dependencies = sys.argv.pop(1).split()

def save_origins():
    origins = {name: sys.modules[name].__file__ for name in dependencies}
    Path("origins.json").write_text(json.dumps(origins))

atexit.register(save_origins)
"""
    names = " ".join(dependencies)
    if arguments[0] == "-c":
        return run_script(folder, "-c", observer + arguments[1], names, *arguments[2:])
    launch = 'sys.argv.pop(0)\nrunpy.run_path(sys.argv[0], run_name="__main__")'
    return run_script(folder, "-c", observer + launch, names, *arguments)


def assert_checkout_dependencies(origins, checkout, dependencies):
    for module, dependency in dependencies.items():
        assert Path(origins[module]).resolve() == (checkout / dependency).resolve()


REVIEW_DEPENDENCIES = {
    "review.decisions": "lib/review/decisions.py",
    "review.history": "lib/review/history.py",
    "quality_metrics.atomic_write": "scripts/quality_metrics/atomic_write.py",
    "quality_metrics": "scripts/quality_metrics/__init__.py",
}


def test_nested_implement_reports_the_batch_budget(tmp_path, checkout):
    state = tmp_path / "state.json"
    task = {"id": "1", "status": "in_progress", "depends_on": []}
    state.write_text(json.dumps({"phase": "tasks", "tasks": [task], "attempts": [], "gate_dispatches": 2}))
    for folder in dependency_layouts(checkout, "implement", REVIEW_DEPENDENCIES):
        result = observe_imports(folder, REVIEW_DEPENDENCIES, "implement-loop-state.py", "--budget", state)
        assert result.returncode == 0, result.stderr
        budget = json.loads(result.stdout)
        assert budget["exhausted"] is False
        assert budget["non_pass_dispatches"] == 2
        assert budget["budget_threshold"] == 6
        origins = json.loads((folder / "origins.json").read_text())
        assert_checkout_dependencies(origins, checkout, REVIEW_DEPENDENCIES)


def test_nested_watch_persists_and_restores_a_watch(tmp_path, checkout):
    key = "shop/orders#12"
    state = {"window_start": "2026-11-28T09:00:00Z", "rounds_spent": 2, "reviewed_shas": ["9f3c2a71b0d4"]}
    write = "import sys, json, watch_state; watch_state.write_state(*sys.argv[1:3], json.loads(sys.argv[3]))"
    read = "import sys, json, watch_state; print(json.dumps(watch_state.read_state(*sys.argv[1:3])))"
    for folder in dependency_layouts(checkout, "watch-pr", REVIEW_DEPENDENCIES):
        directory = tmp_path / folder.name
        saved = observe_imports(folder, REVIEW_DEPENDENCIES, "-c", write, directory, key, json.dumps(state))
        assert saved.returncode == 0, saved.stderr
        writer_origins = json.loads((folder / "origins.json").read_text())
        restored = observe_imports(folder, REVIEW_DEPENDENCIES, "-c", read, directory, key)
        assert restored.returncode == 0, restored.stderr
        assert json.loads(restored.stdout) == state
        reader_origins = json.loads((folder / "origins.json").read_text())
        assert_checkout_dependencies(writer_origins, checkout, REVIEW_DEPENDENCIES)
        assert_checkout_dependencies(reader_origins, checkout, REVIEW_DEPENDENCIES)


def test_nested_performance_check_audits_the_target(tmp_path, checkout):
    target = tmp_path / "orders"
    skill = target / "skills" / "list-orders"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text('---\nname: list-orders\ndescription: "List orders."\n---\n\nList orders.\n')
    dependencies = {"git_ignored": "scripts/git_ignored.py"}
    for folder in dependency_layouts(checkout, PERFORMANCE, dependencies):
        result = observe_imports(folder, dependencies, "check.py", target)
        assert result.returncode == 0, result.stderr + result.stdout
        assert f"# Performance Check - repo ({target})" in result.stdout
        assert "| Skill count (excl. synced/) | 1 | 128 | OK |" in result.stdout
        assert "All budgets met" in result.stdout
        origins = json.loads((folder / "origins.json").read_text())
        assert_checkout_dependencies(origins, checkout, dependencies)


def test_nested_performance_check_recognizes_its_checkout(checkout):
    runner = checkout / "run-tests.py"
    runner.write_text("#!/bin/sh\npwd\necho 'xdist: 1 workers, 1 items'\n"
                      "echo 'pytest: 1 passed, 0 failed, 0 skipped, 0 errors'\n")
    runner.chmod(0o700)
    baselines = checkout / "skills" / PERFORMANCE / "suite-baselines.json"
    for folder in script_locations(checkout, PERFORMANCE):
        result = run_script(folder, "check.py", checkout.parents[1])
        assert result.returncode == 1
        assert f"missing required {checkout}/CLAUDE.md" in result.stderr
        assert str(checkout) in result.stdout.splitlines()
        assert "Suite runtime OVER" in result.stderr
        assert str(baselines) in result.stderr
