"""The code-writing report's inputs, built from transcripts and
the counts file.

Importable module. build_inputs gives code_writing_report's
render_report and backfill_lines the CodeRun records, the
defects map and the nested map they take.

A run's id is the first 12 hex characters of a hash of its
transcript file name and skill, so the same run keeps its id on
every build. A counts row under that id carries the run's
injected-defect count or its no-PR cap row; a run with no row
yet reads as pending, never as 0 defects.
"""

import hashlib
import importlib
import sys
from pathlib import Path

# A caller that loads this file by path has no sibling folder on
# sys.path, so add it before the sibling imports.
sys.path.insert(0, str(Path(__file__).resolve().parent))

code_writing_report = importlib.import_module("code_writing_report")
group_runs = importlib.import_module("group_runs")
isolated_subagent_runs = importlib.import_module("isolated_subagent_runs")
review_runs = importlib.import_module("review_runs")
run_modes = importlib.import_module("run_modes")

RUN_ID_LENGTH = 12


def run_id_of(path, skill):
    key = f"{Path(path).name}:{skill}".encode()
    return hashlib.sha256(key).hexdigest()[:RUN_ID_LENGTH]


def nested_skills_of(skill):
    """The code-writing skills a group skill's run can hold."""
    if skill not in group_runs.GROUP_SKILLS:
        return ()
    return tuple(
        other for other in code_writing_report.DEFECT_SKILLS
        if other != skill)


def pr_state_of(row):
    """merged when the run's row holds a defect count (or marks
    it unavailable), no PR when it holds only a cap row, and
    pending when the counts file has no row for the run yet."""
    store = review_runs.learning_store()
    if row is None:
        return code_writing_report.PR_PENDING
    if (store.INJECTED_DEFECTS_KEY in row
            or store.INJECTED_DEFECTS_UNAVAILABLE_KEY in row):
        return code_writing_report.PR_MERGED
    if any(key in row for key in store.CAP_ROW_KEYS):
        return code_writing_report.PR_NONE
    return code_writing_report.PR_PENDING


def defects_of(counts):
    """{run id: injected-defect count}, None for a run whose
    count the capture marked unavailable."""
    store = review_runs.learning_store()
    defects = {}
    for run_id, row in counts.items():
        if store.INJECTED_DEFECTS_KEY in row:
            defects[run_id] = row[store.INJECTED_DEFECTS_KEY]
        elif store.INJECTED_DEFECTS_UNAVAILABLE_KEY in row:
            defects[run_id] = None
    return defects


def _code_run(path, run, counts, money_usd):
    """The CodeRun of one run over its own span."""
    measured = group_runs.skill_run(path, run)
    run_id = run_id_of(path, run.skill)
    return code_writing_report.CodeRun(
        run_id=run_id,
        skill=run.skill,
        mode=run_modes.mode_of(path, run.skill, (run.start, run.end)),
        developer_minutes=measured.developer_minutes,
        harness_minutes=measured.harness_minutes,
        money_usd=money_usd,
        changed_lines=None,
        inline=run.skill not in isolated_subagent_runs.ISOLATED_SKILLS,
        pr_state=pr_state_of(counts.get(run_id)))


def _span_money(path, run):
    return group_runs.transcript_money(path, run.start, run.end)


def _own_money(path, group):
    """The group run's money with its nested runs' money taken
    out, since the report adds that back."""
    total = _span_money(path, group)
    nested = sum(_span_money(path, run) for run in group.nested)
    return round(total - nested, group_runs.report.FLOAT_NOISE_DIGITS)


def runs_in_transcript(path, counts):
    """(CodeRun, [nested CodeRun]) for each code-writing skill
    the transcript runs."""
    found = []
    for skill in code_writing_report.DEFECT_SKILLS:
        if review_runs.find_run(path, skill).start is None:
            continue
        group = group_runs.read_group_run(
            path, skill, nested_skills_of(skill))
        own = _code_run(path, group, counts, _own_money(path, group))
        nested = [
            _code_run(path, run, counts, _span_money(path, run))
            for run in group.nested]
        found.append((own, nested))
    return found


def build_inputs(paths, counts):
    """(runs, defects, nested) for render_report, over the
    transcripts at paths and the counts file's rows."""
    runs, nested_by_run = [], {}
    for path in paths:
        for own, nested in runs_in_transcript(path, counts):
            runs.append(own)
            if nested:
                nested_by_run[own.run_id] = nested
    return runs, defects_of(counts), nested_by_run
