"""The code-writing skill report.

Shows injected-defect rates per skill and mode, beside each
capped measure and its cap.

Importable module, not a CLI. Every function is pure over plain
input records, so the caller reads the stores and this module
only renders. A run's money is already inclusive of its nested
runs (group_runs.inclusive_run), so it is shown as given.
"""

import importlib
import sys
from collections import namedtuple
from pathlib import Path

# A caller that loads this file by path has no sibling folder on
# sys.path, so add it before the sibling imports.
sys.path.insert(0, str(Path(__file__).resolve().parent))

review_measures_report = importlib.import_module(
    "review_measures_report")

# changed_lines is the lines the run's own commits added or
# changed; None for a run that wrote no code. A run's defects
# are read from the defects count by run_id.
CodeRun = namedtuple(
    "CodeRun",
    "run_id skill mode developer_minutes harness_minutes"
    " money_usd changed_lines")

# The skills that write code, so the only ones with an
# injected-defect count. Every other skill gets caps only.
DEFECT_SKILLS = (
    "implement",
    "address-pr-comments",
    "address-verdicts",
    "address-ai-comments",
    "watch-pr",
)

LINES_PER_RATE = 100
NO_RATE = "n/a"


def _plural(count, noun):
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _group_by(runs, key):
    groups = {}
    for run in runs:
        groups.setdefault(key(run), []).append(run)
    return groups


def _defect_text(runs, defects):
    count = sum(defects.get(run.run_id, 0) for run in runs)
    lines = sum(run.changed_lines or 0 for run in runs)
    rate = (NO_RATE if lines == 0
            else f"{count / lines * LINES_PER_RATE:.1f}")
    return f"{_plural(count, 'defect')}, {rate} per 100 lines"


def _row(label, skill, runs, defects, caps):
    line = review_measures_report._skill_line(
        label, runs, caps.get(skill, {}))
    measures = line.removeprefix(f"  {label}: ")
    if skill not in DEFECT_SKILLS:
        return f"  {label}: {measures}"
    return f"  {label}: {_defect_text(runs, defects)}, {measures}"


def render_report(runs, defects, caps):
    """One row per code-writing skill and mode.

    Each row shows the raw injected-defect count, the defects
    per 100 changed lines, and every capped measure beside its
    cap. A skill with no injected-defect measure shows only the
    capped measures. defects maps run_id to its charged count;
    caps maps skill to {measure field: cap}."""
    groups = _group_by(runs, lambda run: (run.skill, run.mode))
    rows = [
        _row(" ".join(filter(None, key)), key[0], group,
             defects, caps)
        for key, group in groups.items()]
    return "\n".join(rows)

