"""Extra-run yield of one review, read from its verdict."""

import re
from collections import namedtuple

TIER_LINE = re.compile(r"^Tier: (\w+)\s*$", re.MULTILINE)
RUNS_LINE = re.compile(r"^Runs: (\d+)\s*$", re.MULTILINE)

ReviewYield = namedtuple("ReviewYield", "tier runs")


def read_verdict(text):
    """The tier and run count the verdict's stamp lines name."""
    tier = TIER_LINE.search(text)
    runs = RUNS_LINE.search(text)
    return ReviewYield(
        tier=tier.group(1) if tier else None,
        runs=int(runs.group(1)) if runs else None)
