"""The code-writing skill report.

Shows injected-defect rates per skill and mode, beside each
capped measure and its cap.

Importable module, not a CLI. Every function is pure over plain
input records, so the caller reads the stores and this module
only renders. A group run's money gains its nested runs' money
(group_runs.inclusive_run) before it is shown and checked.
"""

import importlib
import sys
from collections import namedtuple
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

# A caller that loads this file by path has no sibling folder on
# sys.path, so add it before the sibling imports.
sys.path.insert(0, str(Path(__file__).resolve().parent))

group_runs = importlib.import_module("group_runs")
review_baseline = importlib.import_module("review_baseline")
review_measures_report = importlib.import_module(
    "review_measures_report")
run_modes = importlib.import_module("run_modes")

# changed_lines is the lines the run's own commits added or
# changed; None for a run that wrote no code. A run's defects
# are read from the defects count by run_id.
#
# inline is True for a run in another skill's main session,
# whose money is not isolated.
#
# pr_state is one of PR_MERGED, PR_PENDING (the PR is still
# open) or PR_NONE (the commits reach no merged PR: the PR
# closed unmerged, or the commits went straight to the default
# branch).
#
# One field, so a run cannot be both pending and without a PR.
#
# unavailable_skips is how many findings the run skipped before
# the INVALID marker shipped, so no transcript tells a wrong
# finding from a right one.
PR_MERGED, PR_PENDING, PR_NONE = "merged", "pending", "no-pr"

CodeRun = namedtuple(
    "CodeRun",
    "run_id skill mode developer_minutes harness_minutes"
    " money_usd changed_lines inline pr_state"
    " unavailable_skips",
    defaults=(False, PR_MERGED, 0))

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
NO_DONE_MARKER = "no done marker"
MODE_UNKNOWN = "mode unknown"
NO_PR_TEXT ="no PR - defects not counted"
PENDING_TEXT = "pending"
NO_DIRECT_RUNS ="no cap - 0 direct runs in the backfill"
INLINE_NOTE ="run inline, money not reliably isolated"

# address-verdicts' money cap waits for a run that is not
# inline, since an inline run's money is not isolated.
MONEY_CAP_PENDING_SKILL = "address-verdicts"
NO_ISOLATED_RUNS = "cap-usd no cap - no isolated runs yet"


def _plural(count, noun):
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _group_by(runs, key):
    groups = {}
    for run in runs:
        groups.setdefault(key(run), []).append(run)
    return groups


def _half_up_rate(count, lines):
    """Defects per 100 lines to one decimal, a tie rounding up:
    2 over 160 lines is 1.25, shown 1.3, where float formatting
    would show 1.2."""
    rate = Decimal(count) * LINES_PER_RATE / Decimal(lines)
    return str(rate.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _is_unread(run, defects):
    """A run whose PR the capture failed to read has its run_id
    mapped to None, so it is neither counted nor rated as 0."""
    return run.run_id in defects and defects[run.run_id] is None


def _defect_text(runs, defects):
    """The counts of the PRs already read stay; a run whose PR
    could not be read reads unavailable beside them."""
    unread = [run for run in runs if _is_unread(run, defects)]
    read = [run for run in runs if run not in unread]
    if not read:
        return f"defects {review_measures_report.UNAVAILABLE}"
    count = sum(defects.get(run.run_id, 0) for run in read)
    lines = sum(run.changed_lines or 0 for run in read)
    rate = NO_RATE if lines == 0 else _half_up_rate(count, lines)
    text = f"{_plural(count, 'defect')}, {rate} per 100 lines"
    if not unread:
        return text
    return (f"{text}, {_plural(len(unread), 'run')} defects"
            f" {review_measures_report.UNAVAILABLE}")


def _row(label, skill, runs, defects, caps):
    line = review_measures_report._skill_line(
        label, runs, caps.get(skill, {}))
    measures = line.removeprefix(f"  {label}: ")
    if any(run.inline for run in runs):
        measures += f", {INLINE_NOTE}"
    if skill == MONEY_CAP_PENDING_SKILL and all(
            run.inline for run in runs):
        measures += f", {NO_ISOLATED_RUNS}"
    if skill not in DEFECT_SKILLS:
        return f"  {label}: {measures}"
    return (f"  {label}: {_defect_or_no_pr_text(runs, defects)},"
            f" {_unavailable_text(runs)}{measures}")


def _defect_or_no_pr_text(runs, defects):
    """Defects count only over runs whose commits reached a
    merged PR. A run with no PR keeps its caps and adds no
    defect. A run whose PR is still open reads pending, never
    no PR."""
    pending = [run for run in runs if run.pr_state == PR_PENDING]
    without_pr = [run for run in runs if run.pr_state == PR_NONE]
    merged = [run for run in runs if run.pr_state == PR_MERGED]
    if not merged and not (pending and without_pr):
        return PENDING_TEXT if pending else NO_PR_TEXT
    notes = [
        f"{_plural(len(group), 'run')} {text}"
        for group, text in ((pending, PENDING_TEXT),
                            (without_pr, NO_PR_TEXT))
        if group]
    if not merged:
        return ", ".join(notes)
    text = _defect_text(merged, defects)
    return f"{text} ({', '.join(notes)})" if notes else text


def _unavailable_text(runs):
    """Skips from before the INVALID marker shipped read
    unavailable and stay out of every defect count."""
    skips = sum(run.unavailable_skips for run in runs)
    if not skips:
        return ""
    noun = "skipped finding" if skips == 1 else "skipped findings"
    return f"{skips} {noun} {review_measures_report.UNAVAILABLE}, "


def render_report(runs, defects, caps, nested=None):
    """One row per code-writing skill and mode.

    Each row shows the raw injected-defect count, the defects
    per 100 changed lines, and every capped measure beside its
    cap. A skill with no injected-defect measure shows only the
    capped measures. defects maps run_id to its charged count;
    caps maps skill to {measure field: cap}.

    nested maps a group run's run_id to the runs it launched,
    such as to-spec's writer, editor and reviewer agents. A
    group row shows its money with those runs' money added, each
    launched agent gets its own row against its own cap, and a
    BREACH line follows for every run over a cap."""
    nested = nested or {}
    inclusive = [
        group_runs.inclusive_run(run, nested.get(run.run_id, []))
        for run in runs]
    launched = [
        agent for run in runs for agent in nested.get(run.run_id, [])]
    rows = _rows(inclusive, defects, caps)
    rows += _rows(launched, defects, caps)
    breaches = [
        line for run in runs
        for line in group_runs.group_breach_lines(
            run, nested.get(run.run_id, []), caps, run.run_id)]
    return "\n".join(rows + breaches)


def _mode_label(run):
    """The run's mode, or "mode unknown" for a skill that has
    modes when its transcript did not show one. A skill with no
    mode carries no label."""
    if run.mode is None and run.skill in run_modes.AUTO_SOLVE_FLAGS:
        return MODE_UNKNOWN
    return run.mode


def _rows(runs, defects, caps):
    groups = _group_by(
        runs, lambda run: (run.skill, _mode_label(run)))
    return [
        _row(" ".join(filter(None, key)), key[0], group,
             defects, caps)
        for key, group in groups.items()]


def _p90_text(measure, runs):
    field, label, value_format, _ = measure
    if not runs:
        return f"{label} {NO_DIRECT_RUNS}"
    values = [getattr(run, field) for run in runs
              if getattr(run, field) is not None]
    if not values:
        return f"{label} {review_measures_report.UNAVAILABLE}"
    percentile = review_measures_report.percentile(
        values, review_baseline.PERCENTILE)
    shown = review_measures_report.shown_value(field, percentile)
    return f"{label} p90 {value_format.format(shown)}"


def _backfill_defect_text(runs, defects):
    """The defects counted over the runs whose PR was read,
    then how many runs read unavailable, as _defect_text
    shows them."""
    unread = [run for run in runs if _is_unread(run, defects)]
    if runs and len(unread) == len(runs):
        return f"defects {review_measures_report.UNAVAILABLE}"
    count = sum(
        defects.get(run.run_id, 0) for run in runs
        if run not in unread)
    text = _plural(count, "defect")
    if not unread:
        return text
    return (f"{text}, {_plural(len(unread), 'run')} defects"
            f" {review_measures_report.UNAVAILABLE}")


def backfill_lines(runs, defects, skills=()):
    """One line per skill over the transcripts on disk.

    Each line shows the skill's run count, flags its runs as
    having no done marker, and gives the 90th-percentile of
    each capped measure. A code-writing skill also shows the
    injected defects counted for those runs.

    skills names the skills the backfill covers: one with no run
    gets a line whose three measures read "no cap - 0 direct
    runs in the backfill"."""
    lines = []
    by_skill = {skill: [] for skill in skills}
    by_skill.update(_group_by(runs, lambda run: run.skill))
    for skill, group in by_skill.items():
        parts = [
            _p90_text(measure, group)
            for measure in review_measures_report.CAPPED_MEASURES]
        if skill in DEFECT_SKILLS:
            parts.append(_backfill_defect_text(group, defects))
        lines.append(
            f"  {skill} ({_plural(len(group), 'run')},"
            f" {NO_DONE_MARKER}): " + ", ".join(parts))
    return lines

