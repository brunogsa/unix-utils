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


def cited_line_hash(content):
    return writer.hash_cited_line(content)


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
    """Each skill's counts the stored PR record holds, as
    {skill: {"findings": {raw, confirmed, final} or None,
    "dropped_by": {stage key: escapes} or None}}. A skill with
    neither is left out."""
    found = {}
    for skill in learning_store.REVIEW_SKILLS:
        findings = {
            name: stored[learning_store.per_skill_key(measure, skill)]
            for measure, name in zip(learning_store.FINDING_MEASURES,
                                     ("raw", "confirmed", "final"))
            if learning_store.per_skill_key(measure, skill) in stored}
        dropped_by = {
            stage: stored[learning_store.escapes_dropped_key(stage, skill)]
            for stage in learning_store.DROP_STAGES
            if learning_store.escapes_dropped_key(stage, skill) in stored}
        if findings or dropped_by:
            found[skill] = {"findings": findings or None,
                            "dropped_by": dropped_by or None}
    return found


def _stages_that_dropped(*, runs, escape):
    """The stage keys of the latest run, among runs that ended
    before the escape's comment, with a Dropped line on the same
    file and cited line content."""
    cited = (escape["path"], cited_line_hash(escape["cited_line"]))
    matching = []
    for run in runs:
        if run.end > escape["at"]:
            continue
        stages = {stage for path, line_hash, stage in run.drops
                  if (path, line_hash) == cited}
        if stages:
            matching.append((run.end, stages))
    return max(matching, key=lambda found: found[0])[1] if matching else set()


def escapes_dropped_by_stage(runs, escapes):
    """The counts keys of how many escapes each stage dropped,
    per skill whose verdict file was read. An escape counts
    under every stage with a matching line in the winning run.
    An escape with no path or cited line matches nothing."""
    counts = {}
    runs_by_skill = {}
    for run in runs:
        if run.drops is not None:
            runs_by_skill.setdefault(run.skill, []).append(run)
    for skill, skill_runs in runs_by_skill.items():
        for stage in learning_store.DROP_STAGES:
            counts[learning_store.escapes_dropped_key(stage, skill)] = 0
        for escape in escapes:
            if not (escape.get("path") and escape.get("cited_line")):
                continue
            for stage in _stages_that_dropped(runs=skill_runs, escape=escape):
                counts[learning_store.escapes_dropped_key(stage, skill)] += 1
    return counts
