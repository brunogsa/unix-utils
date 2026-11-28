"""Classify a merge-time or CI catch as an injected defect.

Importable module, not a CLI. A catch carries the commit that
fixed it. A behavior-changing fix charges one injected defect to
each run that wrote the lines it changed, through defect_blame.
"""
import importlib
from collections import Counter, namedtuple

defect_blame = importlib.import_module("defect_blame")

Catch = namedtuple("Catch", "fix behavior_changing failure",
                   defaults=(None,))


def settle_catch(repo_root, catch):
    """The injected-defect charges the catch settles.

    A fix that does not change behavior settles nothing."""
    if not catch.behavior_changing:
        return Counter()
    return defect_blame.charge_fix(repo_root, catch.fix)
