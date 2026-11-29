"""The review rounds of a PR: how many of its quality-gate runs
had at least one leg finish."""

import importlib

QUALITY_GATE_SKILL = importlib.import_module(
    "review_transcript_runs").QUALITY_GATE_SKILL


def is_finished_leg_of(gate_run, run):
    """True when run is another skill's run whose done marker
    sits inside the quality-gate run's time span. A run that
    crashed before its marker has done_marker_found False."""
    return (
        run.skill != QUALITY_GATE_SKILL
        and run.done_marker_found
        and gate_run.start is not None and gate_run.end is not None
        and run.start is not None and run.end is not None
        and gate_run.start <= run.start and run.end <= gate_run.end)


def count_review_rounds(runs):
    """The number of quality-gate runs in runs with at least one
    finished leg."""
    gate_runs = [run for run in runs if run.skill == QUALITY_GATE_SKILL]
    return sum(
        1 for gate_run in gate_runs
        if any(is_finished_leg_of(gate_run, run) for run in runs))
