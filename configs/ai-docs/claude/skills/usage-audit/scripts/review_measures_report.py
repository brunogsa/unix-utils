"""Review-skill measures report: a pure renderer.

It takes per-PR records built by the caller, plus the caps, and
returns the report text. It reads no file, no clock and no
GitHub, and it spawns nothing.

Record shape (any field may be None, and None renders as
"unavailable", never 0):
- PrRecord: pr_id (opaque id), merged_at, escapes,
  style_suggestions, invalid_suggestions, unreviewed_code_bugs,
  runs (a list of SkillRun).
- SkillRun: skill, developer_minutes, harness_minutes,
  money_usd. Minutes are floats (seconds as a fraction), so
  a run of 30:01 is 30 + 1/60.
- pointers: {id: {"id": ..., "pr_url": ...}} as read by
  learning_store.read_pointers, or None for a missing file. The
  record carries no comment link, so none is rendered.

Caps: {skill: {"developer_minutes": n, "harness_minutes": n,
"money_usd": x}}; a missing key means "no cap".
"""

import math
from collections import namedtuple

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
    ],
)

SkillRun = namedtuple(
    "SkillRun",
    ["skill", "developer_minutes", "harness_minutes", "money_usd"],
)

UNAVAILABLE = "unavailable"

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

COUNT_MEASURES = [
    ("escapes", "escapes"),
    ("style_suggestions", "style suggestions"),
    ("invalid_suggestions", "invalid suggestions"),
    ("unreviewed_code_bugs", "unreviewed-code bugs"),
]


def _count_text(label, value):
    shown = UNAVAILABLE if value is None else str(value)
    return f"{label} {shown}"


def _shown_value(field, value):
    if field in MINUTE_FIELDS:
        return math.ceil(round(value, FLOAT_NOISE_DIGITS))
    return value


def _capped_text(field, label, value, cap, formats):
    value_format, cap_format, show_cap = formats
    if value is None:
        return f"{label} {UNAVAILABLE}"
    shown = value_format.format(_shown_value(field, value))
    if not show_cap:
        return f"{label} {shown}"
    if cap is None:
        return f"{label} {shown} (no cap)"
    return f"{label} {shown} of {cap_format.format(cap)}"


def _sum_or_none(values):
    if any(value is None for value in values):
        return None
    return sum(values)


def _skill_line(skill, runs, run_caps):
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
    return f"  {skill}: " + ", ".join(parts)


def _runs_by_skill(runs):
    grouped = {}
    for run in runs:
        grouped.setdefault(run.skill, []).append(run)
    return grouped


def _breach_lines(record, caps, pr_label):
    lines = []
    for run in record.runs:
        run_caps = caps.get(run.skill, {})
        for field, label, _, _ in CAPPED_MEASURES:
            value = getattr(run, field)
            cap = run_caps.get(field)
            if value is not None and cap is not None and value > cap:
                shown = _shown_value(field, value)
                lines.append(
                    f"BREACH {pr_label}: {run.skill} {label}"
                    f" {shown:g} exceeds cap {cap:g}"
                )
    return lines


def _pr_label(record, pointers):
    entry = (pointers or {}).get(record.pr_id)
    if entry and entry.get("pr_url"):
        return entry["pr_url"]
    return record.pr_id


def _pr_lines(record, caps, pointers):
    pr_label = _pr_label(record, pointers)
    counts = ", ".join(
        _count_text(label, getattr(record, field))
        for field, label in COUNT_MEASURES
    )
    merged_at = record.merged_at or UNAVAILABLE
    lines = [f"PR {pr_label} merged {merged_at}: {counts}"]
    for skill, runs in _runs_by_skill(record.runs).items():
        lines.append(_skill_line(skill, runs, caps.get(skill, {})))
    return lines + _breach_lines(record, caps, pr_label)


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


def _rate_line(skill, records):
    linked = [
        record
        for record in records
        if any(run.skill == skill for run in record.runs)
    ]
    escapes = _sum_or_none([record.escapes for record in linked])
    if escapes is None:
        return f"escape rate {skill}: {UNAVAILABLE}"
    return f"escape rate {skill}: {_rate_text(escapes, len(linked))}"


def render_report(records, caps, pointers=None):
    """Return the report text: one block per PR, then rates."""
    lines = []
    for record in records:
        lines.extend(_pr_lines(record, caps, pointers))
    for skill in _review_skills(records, caps):
        lines.append(_rate_line(skill, records))
    return "\n".join(lines) + "\n"
