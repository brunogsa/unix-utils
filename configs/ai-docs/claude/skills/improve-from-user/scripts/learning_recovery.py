"""The recovery read of /improve-from-user: it settles every
learning whose learning_outcome reads "pending: <PR url>" from
the state of that PR on GitHub, whatever the learning's capture
date.

settle_pending_prs reads the learning store and GitHub, and
writes nothing. It returns the landing records for the caller to
pipe to append-learning-record.py.
"""

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SKILL_SCRIPTS.parents[1] / "usage-audit" / "scripts"))
sys.path.insert(0, str(SKILL_SCRIPTS.parents[2] / "scripts"))

import importlib

import learning_dedupe
import learning_sources

github_reader = importlib.import_module("github_reader")

PENDING_PREFIX = "pending:"
LANDED_OUTCOME = "change landed"
WRITTEN_BY = "improve-from-user"
STATE_CLOSED = "closed"
MERGED = "merged"
CLOSED_UNMERGED = "closed unmerged"
STILL_OPEN = "open"

# What names the finding a landing record closes.
IDENTITY_FIELDS = ("finding_id", "proof_key", "catch_position", "test_path")


def pending_pr_url(learning):
    """The PR URL of a "pending: <PR url>" learning_outcome, or
    None for a learning that is not pending."""
    outcome = learning.get("learning_outcome") or ""
    if not outcome.startswith(PENDING_PREFIX):
        return None
    return outcome[len(PENDING_PREFIX):].strip()


def pending_learnings(folder):
    """The latest learning of each defect that still reads
    pending, in the store's day order."""
    learnings, _ = learning_sources.list_learnings(folder)
    merged = learning_dedupe.merge_learnings(learnings)["queued"]
    return [each for each in merged if pending_pr_url(each)]


def learnings_by_pr(learnings):
    """{PR url: its learnings}, in the order each PR first
    appears."""
    groups: dict[str, list] = {}
    for each in learnings:
        url = pending_pr_url(each) or ""
        groups.setdefault(url, []).append(each)
    return groups


def pull_path(url, learnings, *, resolve_repo):
    """The GitHub API path of the PR, from its number and the
    owner/repo of the checkout its learnings came from."""
    number = learning_sources.pr_key(url)
    if not isinstance(number, int):
        raise github_reader.SourceUnreadable(
            f"no PR number in {url}")
    checkout = learnings[0].get("repo")
    owner_and_repo = resolve_repo(checkout) if checkout else None
    if not owner_and_repo:
        raise github_reader.SourceUnreadable(
            f"no owner/repo for the checkout {checkout}")
    return f"repos/{owner_and_repo}/pulls/{number}"


def read_pr_state(url, learnings, *, runner, resolve_repo, sleep):
    """(MERGED, merge time as UTC text), (CLOSED_UNMERGED, None)
    or (STILL_OPEN, None). Raises SourceUnreadable when the PR
    cannot be read, or answers without a usable state."""
    path = pull_path(url, learnings, resolve_repo=resolve_repo)
    body = github_reader.github_get(runner=runner, path=path, sleep=sleep)
    if body.get("state") != STATE_CLOSED:
        return STILL_OPEN, None
    merged_at = body.get("merged_at")
    if not merged_at:
        return CLOSED_UNMERGED, None
    try:
        merge_time = github_reader.parse_utc_text(merged_at)
    except ValueError as error:
        raise github_reader.SourceUnreadable(
            f"merged_at {merged_at!r} is not a UTC time for {path}"
        ) from error
    return MERGED, github_reader.utc_text(merge_time)


def landing_record(learning, *, url, landed_at, now):
    """The record that decides one learning as landed."""
    record = {field: learning[field] for field in IDENTITY_FIELDS
              if learning.get(field) is not None}
    record.update({
        "pr": url, "learning_outcome": LANDED_OUTCOME,
        "landed_at": landed_at,
        "captured_at": github_reader.utc_text(now),
        "written_by": WRITTEN_BY})
    return record


def settle_pending_prs(folder, *, runner=github_reader.gh_runner,
                       resolve_repo=github_reader.repo_of_cwd,
                       sleep=time.sleep, now=None):
    """{"landed": a landing record per learning of a merged PR,
    "queued_again": the learnings of a PR closed unmerged,
    "still_pending": the learnings of a PR still open or not
    readable, "complete": False when any PR could not be read,
    "failure": naming each such PR and its cause}.

    runner(path) returns (HTTP status, parsed body), as
    github_reader.gh_runner does; resolve_repo(checkout) names
    the owner/repo of a captured checkout. A PR that cannot be
    read leaves its learnings pending and does not stop the
    others."""
    now = now or datetime.now(timezone.utc)
    landed: list[dict] = []
    queued_again: list[dict] = []
    still_pending: list[dict] = []
    failures: list[str] = []
    for url, learnings in learnings_by_pr(
            pending_learnings(folder)).items():
        try:
            state, landed_at = read_pr_state(
                url, learnings, runner=runner,
                resolve_repo=resolve_repo, sleep=sleep)
        except github_reader.SourceUnreadable as error:
            failures.append(f"pending PR {url} unreadable: {error}")
            still_pending.extend(learnings)
            continue
        if state == MERGED:
            landed.extend(
                landing_record(each, url=url, landed_at=landed_at,
                               now=now) for each in learnings)
        elif state == CLOSED_UNMERGED:
            queued_again.extend(learnings)
        else:
            still_pending.extend(learnings)
    result = {"landed": landed, "queued_again": queued_again,
              "still_pending": still_pending,
              "complete": not failures}
    if failures:
        result["failure"] = "; ".join(failures)
    return result
