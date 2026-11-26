"""Extra-run yield of one review, read from its verdict."""

import re
from collections import namedtuple
from pathlib import Path

FIRST_RUN = 1
IMPORTANT_MARK = "[Important]"
FINDING_HEADING = re.compile(r"^### \d+\. .*$", re.MULTILINE)
TIER_LINE = re.compile(r"^Tier: (\w+)\s*$", re.MULTILINE)
RUNS_LINE = re.compile(r"^Runs: (\d+)\s*$", re.MULTILINE)
FOUND_BY_RUNS = re.compile(r"found by \d+ of \d+ runs \(run ([\d, ]+)\)")

FIRST_RUN_FAILED = re.compile(r"^.+ run 1: FAIL\b", re.MULTILINE)

# left_out is None for a review that counts toward the yield,
# else the reason it does not (naming the verdict path).
ReviewYield = namedtuple(
    "ReviewYield", "tier runs adds_unique_important left_out")


def finding_missed_by_first_run(heading):
    """An Important finding whose found-by text omits run 1."""
    if IMPORTANT_MARK not in heading:
        return False
    found_by = FOUND_BY_RUNS.search(heading)
    if found_by is None:
        return False
    runs = {int(run) for run in found_by.group(1).split(",")}
    return FIRST_RUN not in runs


def reason_left_out(tier, runs, text):
    """Why the review cannot count toward the yield, or None."""
    if tier is None or runs is None:
        return "verdict has no Tier line or no Runs line"
    if FIRST_RUN_FAILED.search(text):
        return "a leg's run 1 failed, so nothing shows run 1 missed a finding"
    return None


def read_verdict(text):
    """The tier, the run count, whether a later run added an
    Important finding that run 1 missed, and why the review is
    left out of the yield, if it is."""
    tier = TIER_LINE.search(text)
    runs = RUNS_LINE.search(text)
    tier_name = tier.group(1) if tier else None
    run_count = int(runs.group(1)) if runs else None
    return ReviewYield(
        tier=tier_name,
        runs=run_count,
        adds_unique_important=any(
            finding_missed_by_first_run(heading)
            for heading in FINDING_HEADING.findall(text)),
        left_out=reason_left_out(tier_name, run_count, text))


def left_out_review(path, reason):
    return ReviewYield(
        tier=None, runs=None, adds_unique_important=False,
        left_out=f"{path}: {reason}")


def read_verdict_file(path):
    """read_verdict over the file at path; a file that is gone
    or a verdict that cannot count is left out, its reason
    naming the path."""
    try:
        text = Path(path).read_text()
    except OSError as error:
        return left_out_review(path, f"verdict file cannot be read ({error})")
    read = read_verdict(text)
    if read.left_out is None:
        return read
    return read._replace(left_out=f"{path}: {read.left_out}")
