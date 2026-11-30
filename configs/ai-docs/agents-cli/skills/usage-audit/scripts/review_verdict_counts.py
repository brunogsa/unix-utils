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
import re
import sys
from pathlib import Path

PIPELINE_SCRIPTS = (Path(__file__).resolve().parents[2]
                    / "code-review-pipeline" / "scripts")
sys.path.insert(0, str(PIPELINE_SCRIPTS))

from finding_bodies import checks

review_run_yield = importlib.import_module("review_run_yield")
learning_store = importlib.import_module("learning_store")

WRITER_PATH = PIPELINE_SCRIPTS / "get-confirmed-findings.py"

# The pipeline's severity names, most severe first, so a rename
# there reaches this reader instead of counting 0.
IMPORTANT_TAG, RECOMMENDED_TAG, NIT_TAG = checks.SEVERITY_FAROL

# A finding heading's severity is its first severity tag, since
# address-verdicts may put a "[Done]" or "[AI!: ...]" mark
# before it, e.g.
# "### 2. [Done] [Important][auto-review] `a.py:3-4`".
SEVERITY_TAG = re.compile(
    rf"\[({IMPORTANT_TAG}|{RECOMMENDED_TAG}|{NIT_TAG})\]")


def _load_writer():
    spec = importlib.util.spec_from_file_location(
        "get_confirmed_findings", WRITER_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {WRITER_PATH}")
    writer =importlib.util.module_from_spec(spec)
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
    {"finding_counts": {raw, confirmed, final, important,
    recommended}, "drops": [[path,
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
    headings = review_run_yield.FINDING_HEADING.findall(findings_text)
    final = len(headings)
    confirmed = final + sum(1 for drop in drops if drop[2] == "nit_cap")
    tags = [found.group(1) for heading in headings
            if (found := SEVERITY_TAG.search(heading))]
    return {
        "finding_counts": {
            "raw": confirmed + sum(1 for drop in drops if drop[2] != "nit_cap"),
            "confirmed": confirmed, "final": final,
            "important": tags.count(IMPORTANT_TAG),
            "recommended": tags.count(RECOMMENDED_TAG)},
        "drops": drops}


def _runs_by_skill(runs):
    by_skill = {}
    for run in runs:
        if run.skill in learning_store.REVIEW_SKILLS:
            by_skill.setdefault(run.skill, []).append(run)
    return by_skill


def finding_counts_by_skill(runs):
    """The counts keys of each skill's raw, confirmed and final
    findings, summed over that skill's runs. A skill with any
    run that has no counts (its verdict file gone, or with no
    Dropped heading) gets no sums, only the number of such
    runs, so its counts read unavailable, never a partial
    sum."""
    summed = {}
    for skill, skill_runs in _runs_by_skill(runs).items():
        unreadable = sum(1 for run in skill_runs if run.finding_counts is None)
        if unreadable:
            summed[learning_store.findings_unavailable_key(skill)] = unreadable
            continue
        for measure, name in zip(learning_store.FINDING_MEASURES,
                                 learning_store.FINDING_NAMES):
            key = learning_store.per_skill_key(measure, skill)
            summed[key] = sum(run.finding_counts[name] for run in skill_runs)
    return summed


def severity_counts_for_pr(runs):
    """The counts keys of the PR's final Important and
    Recommended findings, summed over its review runs. Empty for
    a PR with no review run, and for one with any run that has
    no counts (verdict file gone, or saved before severities
    were counted), so its counts read unavailable, never a
    partial sum."""
    review_runs = [run for runs_of_skill in _runs_by_skill(runs).values()
                   for run in runs_of_skill]
    counts = [run.finding_counts for run in review_runs]
    if not counts or any(
            found is None or "important" not in found for found in counts):
        return {}
    return dict(zip(
        learning_store.SEVERITY_FINDING_KEYS,
        (sum(found["important"] for found in counts),
         sum(found["recommended"] for found in counts))))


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
                                     learning_store.FINDING_NAMES)
            if learning_store.per_skill_key(measure, skill) in stored}
        dropped_by = {
            stage: stored[learning_store.escapes_dropped_key(stage, skill)]
            for stage in learning_store.DROP_STAGES
            if learning_store.escapes_dropped_key(stage, skill) in stored}
        findings_unavailable = (
            learning_store.findings_unavailable_key(skill) in stored)
        escapes_unavailable = stored.get(
            learning_store.escapes_unavailable_key(skill))
        if (findings or dropped_by or findings_unavailable
                or escapes_unavailable is not None):
            found[skill] = {
                "findings": findings or None,
                "findings_unavailable": findings_unavailable,
                "dropped_by": dropped_by or None,
                "escapes_unavailable": escapes_unavailable}
    return found


def _stages_that_dropped(*, runs, escape):
    """The stage keys of the latest run, among runs that ended
    before the escape's comment, with a Dropped line on the same
    file and cited line content."""
    cited = (escape["path"], writer.hash_cited_line(escape["cited_line"]))
    matching = []
    for run in runs:
        if run.end > escape["at"]:
            continue
        stages = {stage for path, line_hash, stage in run.drops
                  if (path, line_hash) == cited}
        if stages:
            matching.append((run.end, stages))
    return max(matching, key=lambda found: found[0])[1] if matching else set()


def _skill_escape_counts(skill, skill_runs, escapes):
    readable = [run for run in skill_runs if run.drops is not None]
    unreadable = [run for run in skill_runs if run.drops is None]
    counts = {}
    if readable:
        for stage in learning_store.DROP_STAGES:
            counts[learning_store.escapes_dropped_key(stage, skill)] = 0
    unavailable_key = learning_store.escapes_unavailable_key(skill)
    if unreadable:
        counts[unavailable_key] = 0
    for escape in escapes:
        stages = _stages_that_dropped(runs=readable, escape=escape)
        for stage in stages:
            counts[learning_store.escapes_dropped_key(stage, skill)] += 1
        if not stages and any(run.end <= escape["at"] for run in unreadable):
            counts[unavailable_key] += 1
    return counts


def escapes_dropped_by_stage(runs, escapes):
    """The counts keys of how many escapes each stage dropped,
    per skill. An escape counts under every stage with a
    matching line in the winning readable run; one no readable
    run traces counts as unavailable while a run of that skill
    done before its comment has no readable verdict. An escape
    with no path or cited line matches nothing."""
    traceable = [escape for escape in escapes
                 if escape.get("path") and escape.get("cited_line")]
    counts = {}
    for skill, skill_runs in _runs_by_skill(runs).items():
        counts.update(_skill_escape_counts(skill, skill_runs, traceable))
    return counts
