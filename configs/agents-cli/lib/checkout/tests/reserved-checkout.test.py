import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


def scripts_directory():
    library = Path(__file__).resolve().parents[2]
    if library.name == "mutants":
        library = library.parent
    return library.parent / "scripts"


def test_reject_incomplete_delegation_before_running_the_worktree_lifecycle(*, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(scripts_directory()))
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    from checkout.reserved_checkout import reserved_checkout
    from quality_metrics.tools import ToolError

    monkeypatch.setenv("HARNESS_WORKTREE_RUN", "payments")
    monkeypatch.setenv("HARNESS_WORKTREE_ITEM", "invoice")
    monkeypatch.delenv("HARNESS_WORKTREE_SLOT", raising=False)

    with patch("subprocess.run", side_effect=AssertionError("Incomplete delegation launched a command")):
        with pytest.raises(ToolError, match="Incomplete worktree delegation"):
            with reserved_checkout(tmp_path, "HEAD", "invoice"):
                pytest.fail("Incomplete delegation yielded a checkout")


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
