"""Review-stage keep rule: judge a shipped stage.

A stage is kept when, for every review skill it changes, the
escape rate is not higher after it than before, and every cap
of that skill holds or was raised by hand in a raise that
counts. A skill with no direct runs in the backfill is exempt
from the mandatory-cap rule. Anything else reverts the stage.

judge_stage reads no file, no clock and no GitHub. The report
builds the per-skill windows and calls it; read_stages is the
one function here that reads a file.

- Stage: name, ship_date (an ISO day or datetime, read as UTC),
  skills (the review skills the stage changes), and optionally
  shipped_caps (the caps as the stage shipped them) and raises
  ({skill: {field: CapRaise}}, the caps raised since).
- SkillWindow: escapes and prs (reviewed PRs with a run of the
  skill) in the window, and p90, {capped field: unrounded
  90th-percentile run value}. None for escapes means the
  report cannot tell.
- caps: {skill: {field: cap}}, the renderer's caps shape; a
  missing key means "no cap", except for MANDATORY_CAPS, whose
  omission reverts the stage.
- A window of None means the measures report has no file for
  that side, which reverts the stage. A window with 0 PRs is a
  report.

Comparisons use unrounded values. A value equal to its cap
holds, since a breach is strictly above the cap.
"""

import json
from collections import namedtuple
from pathlib import Path

STAGES_FILE_NAME = "review-stages.json"

KEPT = "kept"
REVERTED = "reverted"
NOT_JUDGED_YET = "not judged yet"

# A stage is judged over month-long windows that grow one day at
# a time until they hold this many reviewed PRs.
WINDOW_DAYS = 30
MIN_REVIEWED_PRS = 20

# Caps every review skill must declare; the dollar cap is not.
MANDATORY_CAPS = ("developer_minutes", "harness_minutes")

Stage = namedtuple(
    "Stage",
    ["name", "ship_date", "skills", "shipped_caps", "raises"],
    defaults=[None, None],
)

SkillWindow = namedtuple("SkillWindow", ["escapes", "prs", "p90"])

CapRaise = namedtuple(
    "CapRaise",
    ["cap", "measured", "by_developer", "own_commit", "reason"],
)


def stages_path(counts_path):
    """The stages file sits beside the review counts file."""
    return Path(counts_path).parent / STAGES_FILE_NAME


def read_stages(path):
    """The shipped stages in the file at path, in file order.

    The file is a JSON list of {"name", "ship_date", "skills"},
    each with an optional "shipped_caps" (the caps shape) and
    "raises" ({skill: {field: CapRaise fields}}).
    A missing file means no stage has shipped: an empty list.
    """
    path = Path(path)
    if not path.exists():
        return []
    return [_read_stage(entry) for entry in json.loads(path.read_text())]


def _read_stage(entry):
    raises = {
        skill: {
            field: CapRaise(**raised) for field, raised in fields.items()
        }
        for skill, fields in entry.get("raises", {}).items()
    }
    return Stage(
        entry["name"],
        entry["ship_date"],
        entry["skills"],
        shipped_caps=entry.get("shipped_caps"),
        raises=raises or None,
    )


def _escape_rate_not_higher(before, after):
    """Cross-multiply the rates: no rounding, no division."""
    if before.prs == 0:
        # No baseline to compare with: caps alone decide.
        return True
    if after.prs == 0 or None in (before.escapes, after.escapes):
        return False
    return after.escapes * before.prs <= before.escapes * after.prs


def _counts_as_raise(raised):
    """A raise counts only when the developer made it by hand,
    in its own change, with a reason, at or above the 90th
    percentile run measured on the day of the raise."""
    return (
        raised.by_developer
        and raised.own_commit
        and bool(raised.reason)
        and raised.cap >= raised.measured
    )


def _effective_cap(cap, raised):
    if raised is not None and _counts_as_raise(raised):
        return raised.cap
    return cap


def _declares_mandatory_caps(skill_caps):
    return all(field in skill_caps for field in MANDATORY_CAPS)


def _caps_hold(after, skill_caps, skill_raises):
    for field, cap in skill_caps.items():
        effective = _effective_cap(cap, skill_raises.get(field))
        p90 = after.p90.get(field)
        if p90 is None or p90 > effective:
            return False
    return True


def judge_stage(before, after, caps, raises=None, exempt=()):
    """KEPT or REVERTED from per-skill windows and caps.

    before and after map each skill the stage changes to its
    SkillWindow in the before-month and the after-month.
    caps holds the caps as the stage shipped them; raises is
    {skill: {field: CapRaise}} for caps raised since.
    A skill in exempt (one with 0 direct runs in the backfill,
    so no cap) is not reverted for missing mandatory caps.
    """
    raises = raises or {}
    for skill, after_window in after.items():
        before_window = before.get(skill)
        if before_window is None or after_window is None:
            return REVERTED
        if not _escape_rate_not_higher(before_window, after_window):
            return REVERTED
        skill_caps = caps.get(skill, {})
        if skill not in exempt and not _declares_mandatory_caps(skill_caps):
            return REVERTED
        if not _caps_hold(after_window, skill_caps, raises.get(skill, {})):
            return REVERTED
    return KEPT
