"""Extra-run yield of one review, read from its verdict."""

import re
from collections import namedtuple

FIRST_RUN = 1
IMPORTANT_MARK = "[Important]"
FINDING_HEADING = re.compile(r"^### \d+\. .*$", re.MULTILINE)
TIER_LINE = re.compile(r"^Tier: (\w+)\s*$", re.MULTILINE)
RUNS_LINE = re.compile(r"^Runs: (\d+)\s*$", re.MULTILINE)
FOUND_BY_RUNS = re.compile(r"found by \d+ of \d+ runs \(run ([\d, ]+)\)")

ReviewYield = namedtuple("ReviewYield", "tier runs adds_unique_important")


def finding_missed_by_first_run(heading):
    """An Important finding whose found-by text omits run 1."""
    if IMPORTANT_MARK not in heading:
        return False
    found_by = FOUND_BY_RUNS.search(heading)
    if found_by is None:
        return False
    runs = {int(run) for run in found_by.group(1).split(",")}
    return FIRST_RUN not in runs


def read_verdict(text):
    """The tier, the run count, and whether a later run added an
    Important finding that run 1 missed."""
    tier = TIER_LINE.search(text)
    runs = RUNS_LINE.search(text)
    return ReviewYield(
        tier=tier.group(1) if tier else None,
        runs=int(runs.group(1)) if runs else None,
        adds_unique_important=any(
            finding_missed_by_first_run(heading)
            for heading in FINDING_HEADING.findall(text)))
