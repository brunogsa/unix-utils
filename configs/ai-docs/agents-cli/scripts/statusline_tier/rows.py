"""Post-processing of ccstatusline's rendered rows: keep only
the second row this account's tier can populate, round percents,
trim edge padding, and show "5h n/a" where an Ultra account has
no five-hour bucket."""

import re

from .values import JqError, index, parse_json_text

PACING_ROW_LINE_NUMBER = 2
SPEND_ROW_LINE_NUMBER = 3
KEEP_EVERY_ROW = 0

SGR = rb"\x1b\[[0-9;]*m"
NBSP = b"\xc2\xa0"
FIVE_HOUR_VALUE = re.compile(
    rb"(" + SGR + rb"5h)((?:" + SGR + rb")*).*?((?:\x20|" + NBSP + rb")+(?:" + SGR + rb")*\xc2\xb7)",
)
DECIMAL_PERCENT = re.compile(rb"([0-9]+\.[0-9]+)%")

# Byte-wise like the perl it replaces: one \xc2, then any \xa0
# run.
LEADING_PADDING = re.compile(rb"\A((?:" + SGR + rb")*)\xc2\xa0+")
ROW = re.compile(rb"[^\n]*\n|[^\n]+\Z")
TRAILING_PADDING = re.compile(NBSP + rb"(?=(?:" + SGR + rb")*\n?\Z)")


def dropped_row(tier):
    """The row number this tier never populates: Enterprise has
    no pacing row, every other known tier has no spend row."""
    tier = tier.lower()
    if tier == "enterprise":
        return PACING_ROW_LINE_NUMBER
    return SPEND_ROW_LINE_NUMBER if tier else KEEP_EVERY_ROW


def is_five_hour_limit_absent(payload):
    """Whether the statusline JSON carries a weekly rate limit
    but no five-hour one, the Ultra shape ccstatusline renders
    as 0%."""
    if not payload:
        return False
    try:
        limits = index(parse_json_text(payload), "rate_limits")
    except JqError:
        return False
    return isinstance(limits, dict) and "seven_day" in limits and "five_hour" not in limits


def _round_half_up(match):
    return b"%d%%" % int(float(match.group(1)) + 0.5)


def tidy_row(row, is_pacing_row_without_five_hour):
    if is_pacing_row_without_five_hour:
        row = FIVE_HOUR_VALUE.sub(rb"\1 n/a\2\3", row, count=1)
    row = DECIMAL_PERCENT.sub(_round_half_up, row)
    row = LEADING_PADDING.sub(rb"\1", row, count=1)
    return TRAILING_PADDING.sub(b"", row)


def filter_rows(rendered, tier, is_five_hour_absent):
    """The rendered bytes with the dropped row removed and every
    kept row tidied; rows keep their own line endings."""
    drop_row = dropped_row(tier)
    kept = []
    for number, row in enumerate(ROW.findall(rendered), start=1):
        if number == drop_row:
            continue
        is_pacing_fix = is_five_hour_absent and number == PACING_ROW_LINE_NUMBER
        kept.append(tidy_row(row, is_pacing_fix))
    return b"".join(kept)
