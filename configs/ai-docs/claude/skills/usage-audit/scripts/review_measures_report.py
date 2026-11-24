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
  money_usd.

Caps: {skill: {"developer_minutes": n, "harness_minutes": n,
"money_usd": x}}; a missing key means "no cap".
"""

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

COUNT_MEASURES = [
    ("escapes", "escapes"),
    ("style_suggestions", "style suggestions"),
    ("invalid_suggestions", "invalid suggestions"),
    ("unreviewed_code_bugs", "unreviewed-code bugs"),
]


def _count_text(label, value):
    shown = UNAVAILABLE if value is None else str(value)
    return f"{label} {shown}"


def _capped_text(label, value, cap, value_format, cap_format):
    if value is None:
        return f"{label} {UNAVAILABLE}"
    shown = value_format.format(value)
    if cap is None:
        return f"{label} {shown} (no cap)"
    return f"{label} {shown} of {cap_format.format(cap)}"


def _run_line(run, run_caps):
    parts = [
        _capped_text(
            label,
            getattr(run, field),
            run_caps.get(field),
            value_format,
            cap_format,
        )
        for field, label, value_format, cap_format in CAPPED_MEASURES
    ]
    return f"  {run.skill}: " + ", ".join(parts)


def _breach_lines(record, caps):
    lines = []
    for run in record.runs:
        run_caps = caps.get(run.skill, {})
        for field, label, _, _ in CAPPED_MEASURES:
            value = getattr(run, field)
            cap = run_caps.get(field)
            if value is not None and cap is not None and value > cap:
                lines.append(
                    f"BREACH {record.pr_id}: {run.skill} {label}"
                    f" {value:g} exceeds cap {cap:g}"
                )
    return lines


def _pr_lines(record, caps):
    counts = ", ".join(
        _count_text(label, getattr(record, field))
        for field, label in COUNT_MEASURES
    )
    merged_at = record.merged_at or UNAVAILABLE
    lines = [f"PR {record.pr_id} merged {merged_at}: {counts}"]
    for run in record.runs:
        lines.append(_run_line(run, caps.get(run.skill, {})))
    return lines + _breach_lines(record, caps)


def render_report(records, caps):
    """Return the report text, one block of lines per PR."""
    lines = []
    for record in records:
        lines.extend(_pr_lines(record, caps))
    return "\n".join(lines) + "\n"
