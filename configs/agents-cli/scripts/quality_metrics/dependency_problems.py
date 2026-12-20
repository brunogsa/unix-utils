"""The problem dicts every dependency tool's runner builds,
whatever its language.
"""

from dataclasses import dataclass
from typing import Optional

CYCLE_KIND = "cycle"
LAYER_KIND = "layer"
LAYER_RULE_PREFIX = "layer-"


@dataclass(frozen=True)
class ToolFindings:
    """One tool run's problems, and the repo-relative files it
    reports having read; None when the tool lists no files."""

    problems: list
    checked_files: Optional[frozenset] = None


def layer_problem(rule, importer, imported):
    return {
        "key": (LAYER_KIND, rule, importer, imported),
        "kind": LAYER_KIND,
        "detail": f"{importer} imports {imported}, breaking {rule}",
        "paths": [importer],
        "other_file": imported,
    }


def cycle_problem(key, detail, paths):
    return {
        "key": (CYCLE_KIND, *key),
        "kind": CYCLE_KIND,
        "detail": detail,
        "paths": paths,
    }
