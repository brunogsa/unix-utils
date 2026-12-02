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
sys.path.insert(0, str(SKILL_SCRIPTS.parents[2] / "lib" / "review" / "scripts"))
sys.path.insert(0, str(SKILL_SCRIPTS.parents[2] / "scripts"))

import importlib

import learning_dedupe
import learning_sources
import learning_window

github_reader = importlib.import_module("github_reader")

PENDING_PREFIX = "pending:"
LANDED_OUTCOME = learning_sources.LEARNING_OUTCOME_LANDED
WRITTEN_BY = "improve-from-user"
STATE_CLOSED = "closed"
MERGED = "merged"
CLOSED_UNMERGED = "closed unmerged"
STILL_OPEN = "open"

# What names the finding a landing record closes.
IDENTITY_FIELDS = ("finding_id", "proof_key", "catch_position", "test_path")

# What the readers need to list a record as a learning again.
READABLE_FIELDS = ("raised_by", "severity", "severity_source",
                   "outcome", "feedback_text", "original_finding", "answer",
                   "review_id", "comment_id", "reviewed_commit", "resolution",
                   "finding_author_kind")


def pending_pr_url(learning):
    """The PR URL of a "pending: <PR url>" learning_outcome, or
    None for a learning that is not pending."""
    outcome = learning.get("learning_outcome") or ""
    if not outcome.startswith(PENDING_PREFIX):
        return None
    return outcome[len(PENDING_PREFIX):].strip()


def queued_learnings(folder):
    """(the latest learning of each defect in the store's day
    order, the failure texts of reading the store). A missing
    store or an unreadable line is a failure, never an empty
    read that looks complete."""
    learnings, unreadable = learning_sources.list_learnings(folder)
    failures = []
    if not Path(folder).is_dir():
        failures.append(f"learning store {folder} is missing")
    if unreadable:
        failures.append(learning_window.failure_text(unreadable))
    return learning_dedupe.merge_learnings(learnings)["queued"], failures


def pending_learnings(folder):
    """(the latest learning of each defect that still reads
    pending, in the store's day order, the store's read
    failures)."""
    queued, failures = queued_learnings(folder)
    return [each for each in queued if pending_pr_url(each)], failures


def learnings_by_pending_url(learnings):
    """{PR url: its learnings}, in the order each PR first
    appears."""
    return learning_sources.group_by(
        learnings, lambda each: pending_pr_url(each) or "")


def pull_path(url, learnings, *, resolve_repo):
    """The GitHub API path of the PR, from its number and the
    owner/repo its URL names; a PR named without one takes the
    owner/repo of the checkout its learnings came from."""
    number = learning_sources.pr_key(url)
    if not isinstance(number, int):
        raise github_reader.SourceUnreadable(
            f"no PR number in {url}")
    owner_and_repo = learning_sources.repo_of_pr_url(
        url) or owner_and_repo_of(learnings, resolve_repo=resolve_repo)
    return f"repos/{owner_and_repo}/pulls/{number}"


def owner_and_repo_of(learnings, *, resolve_repo):
    """The owner/repo of the checkout the learnings came from.
    Raises SourceUnreadable when it cannot be named."""
    checkout = learnings[0].get("repo")
    owner_and_repo = resolve_repo(checkout) if checkout else None
    if not owner_and_repo:
        raise github_reader.SourceUnreadable(
            f"no owner/repo for the checkout {checkout}")
    return owner_and_repo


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
    """The record that decides one learning as landed. It also
    carries the fields that keep it listed as the finding's
    latest learning, so it replaces the pending one."""
    record = {field: learning[field]
              for field in IDENTITY_FIELDS + READABLE_FIELDS
              if learning.get(field) is not None}
    record.update({
        "pr": url, "learning_outcome": LANDED_OUTCOME,
        "landed_at": landed_at,
        "captured_at": github_reader.utc_text(now),
        "written_by": WRITTEN_BY})
    if ("raised_by" not in record or record.get("feedback_text")) and learning.get("note"):
        record["developer_note"] = learning["note"]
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
    pending, failures = pending_learnings(folder)
    for url, learnings in learnings_by_pending_url(pending).items():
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


def branch_learnings(folder):
    """(the latest learning of each defect that names a repo
    and a branch but no PR, in the store's day order, the
    store's read failures)."""
    queued, failures = queued_learnings(folder)
    return [each for each in queued
            if each.get("repo") and each.get("branch")
            and not each.get("pr")], failures


def learnings_by_branch(learnings):
    """{(checkout, branch): its learnings}, in the order each
    branch first appears."""
    return learning_sources.group_by(
        learnings, lambda each: (each["repo"], each["branch"]))


def read_branch_pulls(owner_and_repo, branch, *, runner):
    """Every PR, open or closed, whose head is the branch, read
    through all of GitHub's pages. Raises SourceUnreadable when
    a page cannot be read."""
    owner = owner_and_repo.split("/")[0]
    pages = github_reader.read_github_pages(
        runner=runner, path=f"repos/{owner_and_repo}/pulls",
        params={"head": f"{owner}:{branch}", "state": "all"})
    return [pull for page in pages for pull in page]


def utc_time_of(text, what):
    """The UTC datetime of a UTC text. Raises SourceUnreadable
    naming what the text was when it is missing or not UTC."""
    try:
        timestamp = datetime.fromisoformat(text)
        if timestamp.tzinfo != timezone.utc:
            raise ValueError("expected a zero UTC offset")
        return timestamp
    except (TypeError, ValueError) as error:
        raise github_reader.SourceUnreadable(
            f"{what} {text!r} is not a UTC time") from error


def first_pull_opened_since(pulls, captured_at, path):
    """The URL of the earliest listed PR created at or after
    captured_at, or None when every one opened earlier."""
    captured = utc_time_of(captured_at, "captured_at")
    opened = [(utc_time_of(pull.get("created_at"),
                           f"created_at in {path}"), pull["html_url"])
              for pull in pulls]
    later = sorted(each for each in opened if each[0] >= captured)
    return later[0][1] if later else None


def attach_branch_prs(folder, *, runner=github_reader.gh_runner,
                      resolve_repo=github_reader.repo_of_cwd):
    """{"attached": each branch learning with "pr" set to the
    first PR opened from its branch after its captured_at,
    "unattached": the learnings with no such PR yet or whose
    branch's PRs could not be listed, "complete": False when
    any branch could not be listed, "failure": naming each
    such branch and its cause}.

    A learning never attaches to a PR opened before its capture.
    Writes nothing: the caller records each attachment."""
    attached: list[dict] = []
    unattached: list[dict] = []
    on_branches, failures = branch_learnings(folder)
    for (checkout, branch), learnings in learnings_by_branch(
            on_branches).items():
        try:
            owner_and_repo = owner_and_repo_of(
                learnings, resolve_repo=resolve_repo)
            pulls = read_branch_pulls(
                owner_and_repo, branch, runner=runner)
            urls = [first_pull_opened_since(
                pulls, each["captured_at"], f"the PRs of {branch}")
                for each in learnings]
        except github_reader.SourceUnreadable as error:
            failures.append(
                f"branch {branch} of {checkout} unreadable: {error}")
            unattached.extend(learnings)
            continue
        for each, url in zip(learnings, urls):
            if url:
                attached.append({**each, "pr": url})
            else:
                unattached.append(each)
    result = {"attached": attached, "unattached": unattached,
              "complete": not failures}
    if failures:
        result["failure"] = "; ".join(failures)
    return result
