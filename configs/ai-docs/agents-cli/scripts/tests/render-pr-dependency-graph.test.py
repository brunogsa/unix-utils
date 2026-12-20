"""Blackbox CLI tests for render-pr-dependency-graph.py.

Fixtures: each test writes a throwaway JS tree under tmp_path,
a git repo when it passes a range, and runs the script with the
real dependency-cruiser unless the test stubs it. Nothing reads
the live repo.

Usage:
  ./run-tests.py <this file>
"""

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    GIT_ENV,
    SCRIPTS_DIR,
    commit_all,
    make_repo,
    path_without_tool,
)
from python_cli import run_with_fresh_package

RENDER_SCRIPT = SCRIPTS_DIR / "render-pr-dependency-graph.py"
TOO_LARGE_MESSAGE = "too large to read; narrow the range"

# a.js and b.js import each other; c.js imports a.js; b.js also
# imports d.js, which imports e.js; lonely.js imports nothing.
CYCLE_TREE = {
    "src/a.js": "require('./b');\n",
    "src/b.js": "require('./a');\nrequire('./d');\n",
    "src/c.js": "require('./a');\n",
    "src/d.js": "require('./e');\n",
    "src/e.js": "module.exports = 1;\n",
    "src/lonely.js": "module.exports = 2;\n",
    "README.md": "# fixture\n",
}

DEPCRUISE_CRASH_STUB = """#!/bin/sh
echo "Error: Cannot find module 'acorn-loose'" >&2
exit 1
"""


def run_render(cwd, *arguments, env=None):
    return subprocess.run(
        [sys.executable, str(RENDER_SCRIPT), *arguments],
        cwd=cwd, env=env or GIT_ENV, capture_output=True, text=True, timeout=120,
    )


def run_render_in_process(cwd, *arguments):
    return run_with_fresh_package("quality_metrics", RENDER_SCRIPT, *arguments, cwd=cwd, env=GIT_ENV)


def write_tree(root, files):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def test_draws_the_changed_file_with_its_direct_importers_and_imports_marking_the_cycle(tmp_path):
    repo = make_repo(tmp_path, CYCLE_TREE)
    base = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, env=GIT_ENV,
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    (repo / "src/a.js").write_text("require('./b');\nmodule.exports = 3;\n")
    commit_all(repo, "change a")

    result = run_render(repo, "--range", f"{base}..HEAD")

    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        "flowchart LR\n"
        '  n0["src/a.js"]\n'
        '  n1["src/b.js"]\n'
        '  n2["src/c.js"]\n'
        '  n0 -->|"cycle"| n1\n'
        '  n1 -->|"cycle"| n0\n'
        "  n2 --> n0\n"
        "  classDef changed fill:#fff3b0,stroke:#b58900,stroke-width:3px\n"
        "  class n0 changed\n"
        "  linkStyle 0,1 stroke:#d33,stroke-width:3px\n"
    )


def test_marks_an_import_of_an_outer_layer_with_the_broken_layer_rule(tmp_path):
    tree = write_tree(tmp_path / "tree", {
        "src/app/screen.js": "module.exports = 1;\n",
        "src/domain/rules.js": "require('../app/screen');\n",
    })
    layers = tmp_path / "layers.yaml"
    layers.write_text(
        "source: declared\n"
        "layers:\n"
        "  - name: app\n    paths: [src/app/**]\n"
        "  - name: domain\n    paths: [src/domain/**]\n"
    )

    result = run_render_in_process(tree, "--layers", str(layers), "--files", "src/domain/rules.js")

    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        "flowchart LR\n"
        '  n0["src/app/screen.js"]\n'
        '  n1["src/domain/rules.js"]\n'
        '  n1 -->|"layer-domain"| n0\n'
        "  classDef changed fill:#fff3b0,stroke:#b58900,stroke-width:3px\n"
        "  class n1 changed\n"
        "  linkStyle 0 stroke:#d33,stroke-width:3px\n"
    )


def test_refuses_a_graph_over_500_edges_naming_its_edge_count_and_printing_no_diagram(tmp_path):
    leaf_count = 501
    files = {f"src/leaf{index}.js": "module.exports = 1;\n" for index in range(leaf_count)}
    files["src/hub.js"] = "".join(f"require('./leaf{index}');\n" for index in range(leaf_count))
    tree = write_tree(tmp_path / "tree", files)

    result = run_render_in_process(tree, "--files", "src/hub.js")

    assert result.returncode == 1
    assert result.stdout == ""
    assert f"{leaf_count} edges" in result.stderr
    assert TOO_LARGE_MESSAGE in result.stderr


def test_fails_with_the_reason_when_no_changed_file_is_javascript_or_typescript(tmp_path):
    tree = write_tree(tmp_path / "tree", CYCLE_TREE)

    result = run_render(tree, "--files", "README.md")

    assert result.returncode == 1
    assert result.stdout == ""
    assert "no changed JS/TS file" in result.stderr


def test_fails_with_the_reason_when_dependency_cruiser_is_not_installed(tmp_path):
    tree = write_tree(tmp_path / "tree", CYCLE_TREE)
    env = {**GIT_ENV, "PATH": path_without_tool("depcruise")}

    result = run_render(tree, "--files", "src/a.js", env=env)

    assert result.returncode == 1
    assert result.stdout == ""
    assert "'depcruise' is not installed" in result.stderr


def test_fails_with_the_reason_when_dependency_cruiser_crashes(tmp_path):
    tree = write_tree(tmp_path / "tree", CYCLE_TREE)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "depcruise").write_text(DEPCRUISE_CRASH_STUB)
    (bin_dir / "depcruise").chmod(0o755)
    env = {**GIT_ENV, "PATH": f"{bin_dir}{os.pathsep}{GIT_ENV['PATH']}"}

    result = run_render(tree, "--files", "src/a.js", env=env)

    assert result.returncode == 1
    assert result.stdout == ""
    assert "Cannot find module 'acorn-loose'" in result.stderr


def test_exits_3_with_no_diagram_when_no_changed_file_imports_or_is_imported(tmp_path):
    tree = write_tree(tmp_path / "tree", CYCLE_TREE)

    result = run_render(tree, "--files", "src/lonely.js")

    assert result.returncode == 3
    assert result.stdout == ""
    assert "no dependency edge" in result.stderr
