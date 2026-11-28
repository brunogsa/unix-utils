"""Finding counts and drop stages read from a review run's
verdict file, and their sums per PR and review skill.

The verdict file is written by the code-review-pipeline's
get-confirmed-findings.py, which also owns the format of its
Dropped section. This module reads that section through the
writer's own pattern and hash, so the two cannot drift.

Counting rules:
- final: the findings the verdict lists.
- confirmed: final plus the findings the nit cap dropped.
- raw: confirmed plus every other drop (the bug hunt and the
  confirmation stage).
"""

import importlib
import importlib.util
from pathlib import Path

review_run_yield = importlib.import_module("review_run_yield")
learning_store = importlib.import_module("learning_store")

WRITER_PATH = (Path(__file__).resolve().parents[2]
               / "code-review-pipeline/scripts/get-confirmed-findings.py")


def _load_writer():
    spec = importlib.util.spec_from_file_location(
        "get_confirmed_findings", WRITER_PATH)
    writer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(writer)
    return writer


writer = _load_writer()


def stage_key(stage_label):
    """The drop-stage key of a Dropped line's stage text, which
    reads "confirmation at <confidence>", "nit cap", or the name
    of any earlier stage (counted as the bug hunt)."""
    if stage_label.startswith(writer.STAGE_CONFIRMATION):
        return "confirmation"
    if stage_label == writer.STAGE_NIT_CAP:
        return "nit_cap"
    return "bug_hunt"


def read_verdict_counts(path):
    """The finding counts and the drops of the verdict file, as
    {"finding_counts": {raw, confirmed, final}, "drops": [[path,
    line hash, stage key], ...]}. None when the file cannot be
    read or has no Dropped heading, so its run counts
    nothing."""
    try:
        text = Path(path).read_text()
    except OSError:
        return None
    findings_text, heading, dropped_text = text.partition(writer.DROPPED_HEADING)
    if not heading:
        return None
    drops = []
    for line in dropped_text.splitlines():
        match = writer.DROPPED_LINE_PATTERN.match(line)
        if match:
            drops.append(
                [match["path"], match["line_hash"], stage_key(match["stage"])])
    final = len(review_run_yield.FINDING_HEADING.findall(findings_text))
    confirmed = final + sum(1 for drop in drops if drop[2] == "nit_cap")
    return {
        "finding_counts": {
            "raw": confirmed + sum(1 for drop in drops if drop[2] != "nit_cap"),
            "confirmed": confirmed, "final": final},
        "drops": drops}


def _runs_with_counts(runs):
    return [run for run in runs if run.finding_counts is not None]


def finding_counts_by_skill(runs):
    """The counts keys of each skill's raw, confirmed and final
    findings, summed over that skill's runs that carry
    counts."""
    summed = {}
    for run in _runs_with_counts(runs):
        for measure, name in zip(learning_store.FINDING_MEASURES,
                                 ("raw", "confirmed", "final")):
            key = learning_store.per_skill_key(measure, run.skill)
            summed[key] = summed.get(key, 0) + run.finding_counts[name]
    return summed


def read_skill_findings(stored):
    """Each skill's {raw, confirmed, final} finding counts the
    stored PR record holds. A skill with none is left out."""
    found = {}
    for skill in learning_store.REVIEW_SKILLS:
        findings = {
            name: stored[learning_store.per_skill_key(measure, skill)]
            for measure, name in zip(learning_store.FINDING_MEASURES,
                                     ("raw", "confirmed", "final"))
            if learning_store.per_skill_key(measure, skill) in stored}
        if findings:
            found[skill] = findings
    return found
