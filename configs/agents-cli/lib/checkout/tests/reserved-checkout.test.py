import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def scripts_directory():
    library = Path(__file__).resolve().parents[2]
    if library.name == "mutants":
        library = library.parent
    return library.parent / "scripts"


@pytest.mark.parametrize("mutation", [False, True], ids=["reserved_checkout-ordinary", "reserved_checkout-mutants"])
def test_find_the_worktree_lifecycle_in_both_regular_and_mutation_layouts(tmp_path, mutation, monkeypatch):
    scripts = scripts_directory()
    monkeypatch.syspath_prepend(str(scripts))
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    from checkout import reserved_checkout
    from quality_metrics.python_test_selection import MUTANTS_FOLDER, copy_into_mutants

    harness = tmp_path / "agents-cli"
    library = harness / "lib"
    (library / "checkout").mkdir(parents=True)
    reservation = "checkout/reserved_checkout.py"
    shutil.copy2(reserved_checkout.__file__, library / reservation)
    if mutation:
        copy_into_mutants(library, [reservation])
        library = library / MUTANTS_FOLDER
    result = subprocess.run(
        [sys.executable, "-c", "from checkout.reserved_checkout import LIFECYCLE; print(LIFECYCLE)"],
        cwd=library, env={**os.environ, "PYTHONPATH": str(scripts)},
        capture_output=True, text=True, check=True, timeout=10,
    )
    assert Path(result.stdout.strip()) == harness / "skills/git-worktrees/scripts/worktree-lifecycle.py"
