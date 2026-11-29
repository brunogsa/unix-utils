"""Review-skill measures report: a renderer and a store reader.

render_report takes per-PR records built by the caller, plus the
caps, and returns the report text. It reads no file, no clock
and no GitHub, and it spawns nothing. read_stores is the one
function that reads files: it builds those inputs from the
stores.

Record shape (any field may be None, and None renders as
"unavailable", never 0):
- PrRecord: pr_id (opaque id), merged_at, escapes,
  style_suggestions, invalid_suggestions, unreviewed_code_bugs,
  runs (a list of SkillRun), skill_escapes, no_review_run,
  session_escapes (the in-session-correction share of the
  escapes, which only a transcript can tell from PR-comment
  ones), min_author_date (earliest author date among the PR's
  commits), classifier_version (the number its counts were
  made with; None for a PR counted before it was stored).
- skill_escapes: {skill: [end of the run that decides each
  escape]}, one entry per escape. None renders the rates
  as "unavailable".
- SkillRun: skill, developer_minutes, harness_minutes,
  money_usd, ended_at, submitted_at (the GitHub submit time of
  a backfilled review with no transcript; it stands in for
  ended_at as the period key). Minutes are floats (seconds as a
  fraction), so a run of 30:01 is 30 + 1/60.
- ended_at and the change date are ISO strings or datetimes,
  read as UTC (a naive value is UTC).

Escape rate: escapes over PRs with a linked run of the skill,
a whole percent rounded half up. With a change date, a run's
end picks the period, never the PR's merge date. Percentiles
use the nearest-rank method: the value at rank ceil(p*n/100)
of the sorted values, with no dependency.
- pointers: {id: {"id": ..., "pr_url": ...}} as read by
  learning_store.read_pointers, or None for a missing file. The
  record carries no comment link, so none is rendered.

Caps: {skill: {"developer_minutes": n, "harness_minutes": n,
"money_usd": x}}; a missing key means "no cap".

Unlinked runs: SkillRun values that link to no PR. They are
counted on one "unlinked runs" line and appear in no PR row and
no escape rate's denominator. A breach by an unlinked run is
flagged as a "BREACH unlinked runs" line after the count.
"""

import importlib
import importlib.util
import math
import sys
from collections import namedtuple
from datetime import datetime, timedelta, timezone
from pathlib import Path

# A caller that loads this file by path has no sibling folder on
# sys.path, so add it before the sibling imports.
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

review_runs = importlib.import_module("review_runs")

sys.path.insert(0, str(review_runs.STORE_SCRIPTS))

learning_store = importlib.import_module("learning_store")
skill_caps = importlib.import_module("skill_caps")
review_baseline = importlib.import_module("review_baseline")
review_stage_keep_rule = importlib.import_module("review_stage_keep_rule")
review_verdict_counts = importlib.import_module("review_verdict_counts")
review_store_invalid = importlib.import_module("review_store_invalid")

CAPTURE_SCRIPT_NAME = "capture-review-measures.py"

# Frontmatter cap key -> the renderer's caps key.
CAP_KEY_FIELDS = {
    skill_caps.USD_CAP_KEY: "money_usd",
    "cap-developer-minutes": "developer_minutes",
    "cap-harness-minutes": "harness_minutes",
}

PrRecord = namedtuple(
    "PrRecord",
    [
        "pr_id",
        "merged_at",
        "escapes",
        "style_suggestions",
        "invalid_suggestions",
        "unreviewed_code_bugs",
        "runs",
        "skill_escapes",
        "no_review_run",
        "session_escapes",
        "min_author_date",
        "first_handled_date",
        "lost",
        "skill_findings",
        "classifier_version",
        "invalid_by_skill",
        "important_findings",
        "recommended_findings",
    ],
    defaults=[None] * 11,
)

SkillRun = namedtuple(
    "SkillRun",
    [
        "skill",
        "developer_minutes",
        "harness_minutes",
        "money_usd",
        "ended_at",
        "submitted_at",
        "extra_run_yield",
    ],
    defaults=[None, None, None],
)

# Risk tiers, in the order their yield lines print.
YIELD_TIERS = ("Low", "Medium", "High")

Gaps = namedtuple(
    "Gaps",
    [
        "unlinked_runs",
        "oldest_transcript",
        "invalid_ship_date",
        "last_success",
        "baseline",
        "cap_runs",
        "stages",
        "as_of",
    ],
    defaults=[None, None, None, None, None, None, None, None],
)

StoreInputs = namedtuple("StoreInputs", ["records", "caps", "pointers", "gaps"])

UNAVAILABLE = "unavailable"

# The only review skill whose escapes a lost record still holds:
# they come from PR comments, which the capture refetches.
COMMENT_ONLY_SKILL = "pr-review"

# (SkillRun field and caps key, report label, value format,
# cap format).
CAPPED_MEASURES = [
    ("developer_minutes", "developer minutes", "{:g}", "{:g}"),
    ("harness_minutes", "harness minutes", "{:g}", "{:g}"),
    ("money_usd", "money", "${:.2f}", "${:g}"),
]

# Minutes show rounded up to a whole minute, while the
# breach test compares the unrounded value.
MINUTE_FIELDS = {"developer_minutes", "harness_minutes"}

# Minutes are rounded to this many decimals before the
# ceiling, so float addition noise never adds a minute.
FLOAT_NOISE_DIGITS = 6

PERCENTILES = (50, 90)

COUNT_MEASURES = [
    ("escapes", "escapes"),
    ("style_suggestions", "style suggestions"),
    ("invalid_suggestions", "invalid suggestions"),
    ("unreviewed_code_bugs", "unreviewed-code bugs"),
    ("no_review_run", "no review run"),
]


def _count_text(label, value):
    shown = UNAVAILABLE if value is None else str(value)
    return f"{label} {shown}"


def _length_or_none(items):
    return None if items is None else len(items)


def shown_value(field, value):
    if field in MINUTE_FIELDS:
        return math.ceil(round(value, FLOAT_NOISE_DIGITS))
    return value


def _capped_text(field, label, value, cap, formats):
    value_format, cap_format, show_cap = formats
    if value is None:
        return f"{label} {UNAVAILABLE}"
    shown = value_format.format(shown_value(field, value))
    if not show_cap:
        return f"{label} {shown}"
    if cap is None:
        return f"{label} {shown} (no cap)"
    return f"{label} {shown} of {cap_format.format(cap)}"


def _sum_or_none(values):
    if any(value is None for value in values):
        return None
    return sum(values)


def _findings_text(counts):
    """The skill line's finding counts and drop stages, empty
    for a skill whose verdict files were never read."""
    if counts is None:
        return ""
    text = ""
    if counts["findings_unavailable"]:
        text += ", findings " + ", ".join(
            f"{name} {UNAVAILABLE}"
            for name in learning_store.FINDING_NAMES)
    elif counts["findings"]:
        text += ", findings " + ", ".join(
            f"{name} {counts['findings'][name]}"
            for name in learning_store.FINDING_NAMES)
    stages = []
    if counts["dropped_by"]:
        stages = [f"{stage.replace('_', ' ')} {counts['dropped_by'][stage]}"
                  for stage in learning_store.DROP_STAGES]
    if counts["escapes_unavailable"]:
        stages.append(f"{UNAVAILABLE} {counts['escapes_unavailable']}")
    if stages:
        text += ", escapes dropped by " + ", ".join(stages)
    return text


def capped_measures_text(runs, run_caps):
    """The capped measures of `runs`, comma-joined, with no
    skill label in front."""

    # The cap is per run, so only a lone run shows "of <cap>".
    show_cap = len(runs) == 1
    parts = [
        _capped_text(
            field,
            label,
            _sum_or_none([getattr(run, field) for run in runs]),
            run_caps.get(field),
            (value_format, cap_format, show_cap),
        )
        for field, label, value_format, cap_format in CAPPED_MEASURES
    ]
    return ", ".join(parts)


def _skill_line(skill, runs, run_caps, counts=None, invalid=None):
    invalid_text = ("" if invalid is None
                    else f", invalid suggestions {invalid}")
    return (f"  {skill}: " + capped_measures_text(runs, run_caps)
            + invalid_text + _findings_text(counts))


def _skill_invalid(record, skill):
    """The skill's invalid suggestions on the PR, None while the
    PR's own count is unavailable."""
    if record.invalid_suggestions is None or record.invalid_by_skill is None:
        return None
    return record.invalid_by_skill.get(skill, 0)


def _runs_by_skill(runs):
    grouped = {}
    for run in runs:
        grouped.setdefault(run.skill, []).append(run)
    return grouped


def breaches(run, run_caps):
    """(field, breach text) of each measure over its cap."""
    found = []
    for field, measure_label, _, _ in CAPPED_MEASURES:
        value = getattr(run, field)
        cap = run_caps.get(field)
        if value is not None and cap is not None and value > cap:
            shown = shown_value(field, value)
            found.append((
                field,
                f"{run.skill} {measure_label}"
                f" {shown:g} exceeds cap {cap:g}"))
    return found


def breach_lines(runs, caps, label):
    return [
        f"BREACH {label}: {text}"
        for run in runs
        for _, text in breaches(run, caps.get(run.skill, {}))]


def _pr_label(record, pointers):
    entry = (pointers or {}).get(record.pr_id)
    if entry and entry.get("pr_url"):
        return entry["pr_url"]
    return record.pr_id


def _severity_text(record):
    """The PR's final Important and Recommended counts, empty
    for a PR with no review run and unavailable for one whose
    runs have no readable verdict counts."""
    if record.important_findings is None and not record.runs:
        return ""
    return ", " + ", ".join(
        _count_text(label, value) for label, value in (
            ("important findings", record.important_findings),
            ("recommended findings", record.recommended_findings)))


def _pr_lines(record, caps, pointers):
    pr_label = _pr_label(record, pointers)
    counts = ", ".join(
        _count_text(label, getattr(record, field))
        for field, label in COUNT_MEASURES
    )
    counts += ", " + _count_text(
        "in-session-correction escapes", record.session_escapes
    )
    counts += _severity_text(record)
    merged_at = record.merged_at or UNAVAILABLE
    lines = [f"PR {pr_label} merged {merged_at}: {counts}"]
    for skill, runs in _runs_by_skill(record.runs).items():
        lines.append(_skill_line(
            skill, runs, caps.get(skill, {}),
            (record.skill_findings or {}).get(skill),
            _skill_invalid(record, skill)))
    return lines + breach_lines(record.runs, caps, pr_label)


def _rate_text(escapes, pr_count):
    """Show escapes over PRs with a half-up whole percent."""
    if pr_count == 0:
        return "0/0 (n/a)"

    # Integer math: round() would round 12.5 down to 12.
    percent = (200 * escapes + pr_count) // (2 * pr_count)
    return f"{escapes}/{pr_count} ({percent}%)"


def _review_skills(records, caps):
    skills = list(caps)
    for record in records:
        for run in record.runs:
            if run.skill not in skills:
                skills.append(run.skill)
    return skills


def _utc(value):
    """Read an ISO string or datetime as UTC (naive is UTC)."""
    moment = (
        datetime.fromisoformat(value) if isinstance(value, str) else value
    )
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _escape_ends(records, skill):
    """Deciding-run end per escape; None if one is absent."""
    if any(record.skill_escapes is None for record in records):
        return None
    entries = [record.skill_escapes.get(skill, []) for record in records]
    if any(entry is None for entry in entries):
        return None
    return [_utc(end) for entry in entries for end in entry]


def _linked_records(records, skill):
    return [
        record
        for record in records
        if any(run.skill == skill for run in record.runs)
    ]


def _rate_line(skill, records):
    linked = _linked_records(records, skill)
    ends = _escape_ends(linked, skill)
    if ends is None:
        return f"escape rate {skill}: {UNAVAILABLE}"
    return f"escape rate {skill}: {_rate_text(len(ends), len(linked))}"


def _run_end(run):
    """A transcript-less run has only its GitHub submit time."""
    end = run.ended_at or run.submitted_at
    return None if end is None else _utc(end)


def _period_runs(records, skill, in_period):
    return [
        run
        for record in records
        for run in record.runs
        if run.skill == skill
        and _run_end(run) is not None
        and in_period(_run_end(run))
    ]


def percentile(values, percent):
    """Nearest-rank percentile: value at rank ceil(p*n/100)."""
    rank = -(-percent * len(values) // 100)
    return sorted(values)[rank - 1]


def _measure_values(runs, field):
    return [getattr(run, field) for run in runs if getattr(run, field) is not None]


def _percentiles_text(measure, runs, cap):
    field, label, value_format, cap_format = measure
    values = _measure_values(runs, field)
    if not values:
        return f"{label} {UNAVAILABLE}"
    p50, p90 = (
        value_format.format(shown_value(field, percentile(values, percent)))
        for percent in PERCENTILES
    )
    cap_text = "no cap" if cap is None else f"cap {cap_format.format(cap)}"
    return f"{label} p50 {p50}, p90 {p90} ({cap_text})"


def _period_line(skill, name, records, run_caps, in_period):
    runs = _period_runs(records, skill, in_period)

    # A run's end picks the period, never the PR's merge date.
    linked = [
        record
        for record in records
        if _period_runs([record], skill, in_period)
    ]
    ends = _escape_ends(records, skill)
    if ends is None:
        rate = UNAVAILABLE
    else:
        rate = _rate_text(sum(in_period(end) for end in ends), len(linked))
    parts = [f"escape rate {rate}"] + [
        _percentiles_text(measure, runs, run_caps.get(measure[0]))
        for measure in CAPPED_MEASURES
    ]
    return f"{skill} {name}: " + ", ".join(parts)


def _period_lines(skill, records, run_caps, change_date):
    boundary = _utc(change_date)
    day = boundary.strftime("%Y-%m-%d")
    return [
        _period_line(
            skill, f"before {day}", records, run_caps, lambda end: end < boundary
        ),
        _period_line(
            skill,
            f"on or after {day}",
            records,
            run_caps,
            lambda end: end >= boundary,
        ),
    ]


def _first_run_end(record, skill):
    """End of the PR's earliest run of the skill, or None.

    A run has no start time, so the earliest end stands in.
    """
    ends = [
        end
        for run in record.runs
        if run.skill == skill and (end := _run_end(run)) is not None
    ]
    return min(ends) if ends else None


def _first_run_in(record, skill, in_period):
    """Whether the PR's first run of the skill is in period."""
    first = _first_run_end(record, skill)
    return first is not None and in_period(first)


def _skill_window(skill, records, in_period):
    """The keep rule's SkillWindow for one side of a stage.

    A PR belongs to the window of its first run of the skill.
    """
    runs = _period_runs(records, skill, in_period)
    linked = [
        record
        for record in records
        if _first_run_in(record, skill, in_period)
    ]
    ends = _escape_ends(linked, skill)
    escapes = (
        None if ends is None else sum(in_period(end) for end in ends)
    )
    p90 = {}
    for field, _, _, _ in CAPPED_MEASURES:
        values = _measure_values(runs, field)
        if values:
            p90[field] = percentile(values, 90)
    return review_stage_keep_rule.SkillWindow(escapes, len(linked), p90)


def _reviewed_prs_in(records, skills, in_window):
    """PRs whose first run of any skill is in the window."""
    return sum(
        any(_first_run_in(record, skill, in_window) for skill in skills)
        for record in records
    )


def _after_window_end(stage, records, as_of):
    """End of the stage's after-window, or None until it holds
    enough reviewed PRs.

    The window starts at the ship date and is 30 days at the
    least. It grows one day at a time, never past the day the
    report is read, until it holds 20 reviewed PRs.
    """
    if as_of is None:
        return None
    boundary = _utc(stage.ship_date)
    read_at = _utc(as_of)
    days = review_stage_keep_rule.WINDOW_DAYS
    while boundary + timedelta(days=days) <= read_at:
        end = boundary + timedelta(days=days)
        reviewed = _reviewed_prs_in(
            records, stage.skills, lambda run_end: boundary <= run_end < end
        )
        if reviewed >= review_stage_keep_rule.MIN_REVIEWED_PRS:
            return end
        days += 1
    return None


def _earliest_run_end(records, skills):
    """End of the earliest run of any of the skills, or None."""
    ends = [
        end
        for record in records
        for run in record.runs
        if run.skill in skills and (end := _run_end(run)) is not None
    ]
    return min(ends) if ends else None


def _before_window_start(stage, records, floor):
    """Start of the stage's before-window.

    The window ends at the ship date and is 30 days at the
    least. It grows back one day at a time until it holds 20
    reviewed PRs, but never past floor (the previous stage's
    ship date, or for the first stage its earliest recorded
    run), so it can end up holding fewer.
    """
    boundary = _utc(stage.ship_date)
    days = review_stage_keep_rule.WINDOW_DAYS
    if floor is None:
        return boundary - timedelta(days=days)
    while True:
        start = boundary - timedelta(days=days)
        if start <= floor:
            return floor
        reviewed = _reviewed_prs_in(
            records, stage.skills, lambda end: start <= end < boundary
        )
        if reviewed >= review_stage_keep_rule.MIN_REVIEWED_PRS:
            return start
        days += 1


def _skills_without_direct_runs(baseline):
    """Skills with 0 direct runs in the backfill: no cap."""
    if baseline is None:
        return ()
    return tuple(
        skill
        for skill, entry in baseline["skills"].items()
        if entry["direct_runs"] == 0
    )


def _stage_verdict_line(stage, records, caps, gaps, previous_ship):
    prefix = f"stage {stage.name} keep verdict: "
    boundary = _utc(stage.ship_date)
    window_end = _after_window_end(stage, records, gaps.as_of)
    if window_end is None:
        return prefix + review_stage_keep_rule.NOT_JUDGED_YET
    floor = (
        _earliest_run_end(records, stage.skills)
        if previous_ship is None
        else _utc(previous_ship)
    )
    before_start = _before_window_start(stage, records, floor)

    def in_before_window(end):
        return before_start <= end < boundary

    before = {
        skill: _skill_window(skill, records, in_before_window)
        for skill in stage.skills
    }
    before_prs = _reviewed_prs_in(records, stage.skills, in_before_window)
    after = {
        skill: _skill_window(
            skill, records, lambda end: boundary <= end < window_end
        )
        for skill in stage.skills
    }
    verdict = review_stage_keep_rule.judge_stage(
        before,
        after,
        stage.shipped_caps or caps,
        raises=stage.raises,
        exempt=_skills_without_direct_runs(gaps.baseline),
    )
    if before_prs < review_stage_keep_rule.MIN_REVIEWED_PRS:
        verdict += f" (before-month PRs: {before_prs})"
    return prefix + verdict


def _previous_ship_date(stage, stages):
    """Latest ship date among the earlier-shipped stages."""
    earlier = [
        other.ship_date
        for other in stages
        if _utc(other.ship_date) < _utc(stage.ship_date)
    ]
    return max(earlier, key=_utc) if earlier else None


def _without_run_values(runs):
    return [
        run._replace(
            developer_minutes=None, harness_minutes=None, money_usd=None
        )
        for run in runs
    ]


def _without_transcript_values(record):
    """Blank what only a transcript tells; keep the runs."""
    return record._replace(
        session_escapes=None, runs=_without_run_values(record.runs)
    )


def _without_lost_values(record):
    """Keep only what PR comments refetch."""
    skill_escapes = record.skill_escapes
    if skill_escapes is not None:
        skill_escapes = {
            skill: ends if skill == COMMENT_ONLY_SKILL else None
            for skill, ends in skill_escapes.items()
        }
    return _without_transcript_values(record)._replace(
        invalid_suggestions=None,
        unreviewed_code_bugs=None,
        no_review_run=None,
        skill_escapes=skill_escapes,
    )


def _counted_yields(records, tier):
    """Counted yields of the tier's reviews of 2+ runs."""
    return [
        run.extra_run_yield
        for record in records
        for run in record.runs or []
        if run.extra_run_yield is not None
        and run.extra_run_yield["left_out"] is None
        and run.extra_run_yield["tier"] == tier
        and run.extra_run_yield["runs"] >= 2
    ]


def _yield_line(records, tier):
    """Reviews with an extra-run Important finding over the
    tier's reviews of 2+ runs; N/A with none. No cap applies."""
    counted = _counted_yields(records, tier)
    shown = (
        "N/A"
        if not counted
        else _rate_text(
            sum(1 for entry in counted if entry["adds_unique_important"]),
            len(counted),
        )
    )
    return f"extra-run yield {tier}: {shown}"


def _lost_records_line(records, pointers):
    labels = [
        _pr_label(record, pointers) for record in records if record.lost
    ]
    return "lost records: " + (", ".join(labels) if labels else "none")


def _classifier_versions_line(records):
    """Each classifier version the PRs were counted with, so a
    reader sees when counts mix versions. A PR counted before
    the version was stored shows as "unversioned"."""
    versions = sorted(
        {r.classifier_version for r in records if r.classifier_version is not None}
    )
    shown = [str(version) for version in versions]
    if any(r.classifier_version is None for r in records):
        shown.append("unversioned")
    return "classifier versions: " + (", ".join(shown) or "none")


def _last_success_line(last_success):
    """Each source's last success date; None never succeeded."""
    if last_success is None:
        return f"last success: {UNAVAILABLE}"
    shown = ", ".join(
        f"{source} "
        + (UNAVAILABLE if read_at is None else _utc(read_at).strftime("%Y-%m-%d"))
        for source, read_at in sorted(last_success.items())
    )
    return f"last success: {shown or UNAVAILABLE}"


def _predates_transcripts(record, oldest_transcript):
    if oldest_transcript is None or record.min_author_date is None:
        return False
    return _utc(record.min_author_date) < _utc(oldest_transcript)


def _handled_before_invalid_marker(record, invalid_ship_date):
    if invalid_ship_date is None or record.first_handled_date is None:
        return False
    return _utc(record.first_handled_date) < _utc(invalid_ship_date)


def render_report(
    records, caps, pointers=None, change_date=None, gaps=None
):
    """Return the report text: one block per PR, then rates.

    With a change_date, each skill also gets a before and an
    on-or-after line, split by the end of the run that decides
    each catch's side.

    gaps (a Gaps) holds what the PR records cannot place; its
    last_success is {source: UTC datetime, or None when every
    read of that source failed}, as the capture's
    read_last_success returns it, shown on the "last success"
    line (None for the whole map reads "unavailable").

    Each of gaps.stages (review_stage_keep_rule.Stage values)
    gets one "stage <name> keep verdict" line: kept or
    reverted, judged by review_stage_keep_rule over the runs
    before and after the stage's ship date.

    A stage's after-window is 30 days at the least and grows one
    day at a time, up to gaps.as_of (when the report is read),
    until it holds 20 reviewed PRs. Until then, and when as_of
    is None, its line reads "not judged yet".

    A stage's before-window ends at its ship date and grows back
    the same way, but never past the previous stage's ship date
    (for the first stage, its skills' earliest recorded run).
    When it then holds fewer than 20 reviewed PRs, the verdict
    states how many it held.

    A stage with shipped_caps is judged against those caps, not
    the current ones, so only a raise that counts (its raises)
    lifts a cap. Without them, the current caps stand in.

    Unlinked runs are counted only, never shown in a PR block
    or a rate; None renders as "unavailable". A record whose
    min_author_date is before oldest_transcript may hold a run
    no transcript shows, so its minutes, money and
    in-session-correction escapes read "unavailable". It stays
    in its known runs' skills' denominators.

    A record whose first_handled_date (earliest date an
    address-skill run handled one of its AI findings) is before
    invalid_ship_date, the day the INVALID marker shipped, reads
    invalid suggestions "unavailable": the marker did not exist
    to record them.

    A record marked lost (its counts record was deleted after
    its transcripts expired) is listed on the "lost records"
    line. Only what PR comments refetch stays: escapes against
    pr-review and the style-suggestion count. The refetch is
    the capture's job; this renderer reads the flag only.
    """
    gaps = gaps or Gaps()
    predating = [
        _predates_transcripts(record, gaps.oldest_transcript)
        for record in records
    ]
    records = [
        _without_transcript_values(record) if predates else record
        for record, predates in zip(records, predating)
    ]
    records = [
        _without_lost_values(record) if record.lost else record
        for record in records
    ]
    records = [
        record._replace(invalid_suggestions=None)
        if _handled_before_invalid_marker(record, gaps.invalid_ship_date)
        else record
        for record in records
    ]
    lines = []
    for record, predates in zip(records, predating):
        lines.extend(_pr_lines(record, caps, pointers))
        if predates and not record.runs:
            lines.append(review_baseline.UNKNOWN_RUN_VALUES_LINE)
    for skill in _review_skills(records, caps):
        lines.append(_rate_line(skill, records))
        if change_date is not None:
            lines.extend(
                _period_lines(skill, records, caps.get(skill, {}), change_date)
            )
    for stage in gaps.stages or []:
        lines.append(
            _stage_verdict_line(
                stage,
                records,
                caps,
                gaps,
                _previous_ship_date(stage, gaps.stages),
            )
        )
    lines.extend(_yield_line(records, tier) for tier in YIELD_TIERS)
    lines.append(_lost_records_line(records, pointers))
    lines.append(_classifier_versions_line(records))
    lines.append(
        _count_text("unlinked runs", _length_or_none(gaps.unlinked_runs))
    )
    lines.extend(
        breach_lines(gaps.unlinked_runs or [], caps, "unlinked runs")
    )
    lines.extend(
        review_baseline.baseline_lines(
            gaps.baseline, caps, gaps.cap_runs or {}
        )
    )
    lines.append(_last_success_line(gaps.last_success))
    return "\n".join(lines) + "\n"


def _capture_module():
    spec = importlib.util.spec_from_file_location(
        "capture_review_measures", SCRIPTS_DIR / CAPTURE_SCRIPT_NAME
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_report_caps(collected_caps):
    """Caps by renderer key; a skill with none is left out."""
    caps = {}
    for name, entry in collected_caps.items():
        declared = {
            CAP_KEY_FIELDS[key]: value
            for key, value in entry["caps"].items()
            if key in CAP_KEY_FIELDS
        }
        if declared:
            caps[name] = declared
    return caps


def _saved_runs(run_values, pr_url):
    """The PR's saved runs; a run without money has None."""
    return [
        SkillRun(
            skill=saved["skill"],
            developer_minutes=saved.get("developer_minutes"),
            harness_minutes=saved.get("harness_minutes"),
            money_usd=saved.get("money_usd"),
            ended_at=(
                None
                if saved.get("end") is None
                else datetime.fromtimestamp(saved["end"], timezone.utc)
            ),
            extra_run_yield=saved.get("extra_run_yield"),
        )
        for saved in run_values.get(pr_url, {}).values()
    ]


def _read_pointers_or_none(pointers_folder):
    """None for a missing pointers file, so ids show opaque."""
    path = Path(pointers_folder) / learning_store.POINTERS_FILE_NAME
    return learning_store.read_pointers(path) if path.exists() else None


def _stored_pr_record(pr_id, stored, runs, invalid_by_skill):
    """The PR's record from its counts entry, its saved runs,
    and its {skill: invalid suggestions} (None when
    unavailable)."""
    return PrRecord(
        pr_id=pr_id,
        merged_at=stored.get("merged_at"),
        escapes=stored.get("escapes"),
        style_suggestions=stored.get("style_suggestions"),
        invalid_suggestions=(
            None if invalid_by_skill is None
            else sum(invalid_by_skill.values())),
        unreviewed_code_bugs=stored.get("unreviewed_code_bugs"),
        skill_escapes=stored.get("skill_escapes"),
        no_review_run=stored.get("no_review_run"),
        runs=runs,
        lost=stored.get("lost"),
        min_author_date=stored.get("min_author_at"),
        skill_findings=review_verdict_counts.read_skill_findings(stored),
        classifier_version=stored.get("classifier_version"),
        invalid_by_skill=invalid_by_skill,
        important_findings=stored.get("important_findings"),
        recommended_findings=stored.get("recommended_findings"),
    )


def read_stores(stores, caps_roots):
    """Read the stores into the renderer's inputs.

    stores is a capture-review-measures Stores value. Only what
    the stores hold is read, so a deleted transcript changes
    nothing. A PR's invalid suggestions, per review skill, are
    counted from the INVALID outcome records of the learning
    folder stores.learning_folder; with no folder, or no record
    of the PR, they stay None. A measure the counts file does
    not carry (in-session-correction escapes, and the style
    suggestions and unreviewed-code bugs of a PR saved before
    those were stored) stays None and renders
    "unavailable". Per-skill escapes are read from the counts
    value skill_escapes, and a run's money from the saved run
    value money_usd, each only when the store holds it; without
    it, escapes and money stay None and render "unavailable".

    Each record's min_author_date is its counts value
    min_author_at, and the oldest transcript date is the
    baseline file's. No store holds the unlinked runs or the
    INVALID ship date, so they stay None: unlinked runs render
    "unavailable" and the INVALID date rule does not apply.

    The shipped stages come from the stages file beside the
    counts file (none when it is missing), and as_of is the
    time of this read.
    """
    counts = learning_store.read_counts(stores.counts_path)
    pointers = _read_pointers_or_none(stores.pointers_folder)
    run_values = review_runs.read_run_values(
        Path(stores.run_values_folder) / review_runs.RUN_VALUES_FILE_NAME
    )
    invalid_by_pr = review_store_invalid.read_invalid_by_pr(
        stores.learning_folder)
    records = []
    for pr_id, stored in counts.items():
        pr_url = (pointers or {}).get(pr_id, {}).get("pr_url")
        records.append(_stored_pr_record(
            pr_id, stored, _saved_runs(run_values, pr_url),
            review_store_invalid.invalid_for_pr(invalid_by_pr, pr_url)))
    last_success = _capture_module().read_last_success(stores.pointers_folder)
    collected_caps = skill_caps.collect_caps(caps_roots)
    baseline = review_baseline.read_baseline(
        review_baseline.baseline_path(stores.counts_path)
    )
    return StoreInputs(
        records,
        _read_report_caps(collected_caps),
        pointers,
        Gaps(
            stages=review_stage_keep_rule.read_stages(
                review_stage_keep_rule.stages_path(stores.counts_path)
            ),
            as_of=datetime.now(timezone.utc),
            oldest_transcript=(baseline or {}).get(review_baseline.DATE_KEY),
            last_success=last_success,
            baseline=baseline,
            cap_runs=review_baseline.cap_run_counts(
                collected_caps, CAP_KEY_FIELDS
            ),
        ),
    )
