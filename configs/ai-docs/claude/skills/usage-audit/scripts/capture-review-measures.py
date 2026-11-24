"""
capture-review-measures.py - the review-measure capture runner.

Usage:
  capture-review-measures.py
  capture-review-measures.py --help

stdin: none
stdout: one line per source not read or problem absorbed
exit: 0 when every source was read, 1 when one was not
"""

import argparse
import importlib
import itertools
import json
import re
import subprocess
import sys
import time
import warnings
from collections import namedtuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, NamedTuple
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))

review_baseline = importlib.import_module("review_baseline")
review_session_catches = importlib.import_module("review_session_catches")
review_run_links = importlib.import_module("review_run_links")
usage_report_core = importlib.import_module("usage_report_core")
parse_ts = usage_report_core.parse_ts

import review_comment_catches  # noqa: E402
import review_runs  # noqa: E402

sys.path.insert(0, str(review_runs.STORE_SCRIPTS))

RETENTION_DAYS = importlib.import_module("retention").RETENTION_DAYS

LAST_SUCCESS_FILE_NAME = "last-success.json"
TRANSCRIPT_GAPS_FILE_NAME = "transcript-gaps.json"

# Kept beside run-values.json but never inside it, because every
# reader of that file takes its top-level keys for PR URLs.
UNLINKED_RUNS_FILE_NAME = "unlinked-runs.json"

TRANSCRIPTS_SOURCE = "transcripts"
UTC_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
HTTP_OK = 200
HTTP_RATE_LIMITED = 429
GITHUB_RATE_LIMIT_RETRIES = 3
GITHUB_RETRY_DELAY_SECONDS = 2
HTTP_HEAD_END = "\r\n\r\n"
GITHUB_PAGE_SIZE = 100
GITHUB_SEARCH_RESULT_CAP = 1000
GITHUB_BOT_USER_TYPE = "Bot"
TEAMMATE_AUTHOR_KIND = "teammate"
HEADROOM_SCRIPT_NAME = "check-machine-headroom.sh"
REPO_LIST_FILE_NAME = "review-repos.txt"
DEFAULT_PROJECTS_FOLDER = Path.home() / ".claude" / "projects"
REVIEW_SKILLS = (
    "auto-review", "pr-review", "code-review-pipeline", "quality-gate",
    "metrics-review")
PR_REVIEW_SKILL = "pr-review"
PR_URL_PATTERN = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/pull/\d+")

NO_CLASSIFIER_REASON = "no comment classifier is configured"

# reason is the cause of a failure that names no PR (the text of
# the unreadable read, or a missing classifier); it is None when
# pr_urls name the PRs whose comments could not be read.
SourceFailure = namedtuple(
    "SourceFailure", "source pr_urls reason", defaults=(None,))


class SourceUnreadable(Exception):
    """An injected reader raises this when its source still
    cannot be read after the reader's own retries."""


@dataclass(frozen=True)
class CaptureResult:
    """failures holds one SourceFailure per source not read.
    warnings holds one line per problem the capture absorbed,
    so the exit code stays 0 for them."""

    failures: list
    warnings: list = field(default_factory=list)

    @property
    def exit_code(self):
        return 1 if self.failures else 0

    @property
    def message(self):
        failure_lines = [
            f"{failure.source} could not be read: {failure.reason}"
            if failure.reason else
            f"{failure.source} could not be read; PRs not read: "
            + ", ".join(failure.pr_urls)
            for failure in self.failures]
        return "\n".join(failure_lines + self.warnings)


# Where the capture writes: the committed counts file, the
# gitignored pointers folder (it also holds the timestamp
# file), the run values folder, and the learning records
# folder (default: inside the pointers folder).
Stores = namedtuple(
    "Stores", "counts_path pointers_folder run_values_folder learning_folder",
    defaults=(None,))

SKILLS_RELATIVE_FOLDER = Path("configs/ai-docs/claude/skills")
REPO_ROOT = Path(__file__).resolve().parents[5]


def utc_text(moment):
    """The moment as UTC text in UTC_TIME_FORMAT."""
    return moment.astimezone(timezone.utc).strftime(UTC_TIME_FORMAT)


def parse_utc_text(text):
    """The UTC datetime a UTC_TIME_FORMAT text names."""
    return datetime.strptime(text, UTC_TIME_FORMAT).replace(
        tzinfo=timezone.utc)


def default_stores(repo_root=REPO_ROOT):
    """The store paths inside repo_root: the committed counts
    file, and three folders the repo's .gitignore lists."""
    skills = Path(repo_root) / SKILLS_RELATIVE_FOLDER
    return Stores(
        counts_path=skills / "usage-audit/usage-history/review-counts.json",
        pointers_folder=skills / "usage-audit/review-pointers",
        run_values_folder=skills / "improve-from-user/run-values",
        learning_folder=skills / "improve-from-user/learning-store")


def machine_has_headroom():
    """True only when the headroom script answers GO (exit 0).
    A NO-GO, an UNKNOWN (exit 2) or a script that cannot run
    all read as no headroom, so a capture never starts on a
    machine it could not measure."""
    script = review_runs.STORE_SCRIPTS / HEADROOM_SCRIPT_NAME
    try:
        return subprocess.run(
            [str(script)], capture_output=True, check=False).returncode == 0
    except OSError:
        return False


class Readers(NamedTuple):
    """The injected readers, each called with keyword arguments.
    prs are the PRs the capture's searches found.

    search_prs takes (repo, since); fetch_comment_pages takes
    (pr); is_headroom_go takes nothing.

    changed_transcripts takes (since) and runs_in_transcript
    takes (path, prs); None for either reads the real projects
    folder (transcript_readers).

    runs_for_pr takes (pr) and returns the PR's review runs;
    None reads them from the run values store
    (default_runs_for_pr).

    classify_comments takes (pr, pages) and returns the pages
    with the judged fields filled; None means no classifier is
    configured, and every GitHub source fails.

    fetch_review_submit takes (pr, run) and returns the epoch
    the run's pr-review review was submitted, or None; None
    reads every run as never submitted.

    is_counted_pr takes (pr) and returns whether the PR's
    comments are counted; None counts every found PR. A PR that
    is not counted still takes the review runs linked to it."""

    search_prs: Callable
    fetch_comment_pages: Callable
    changed_transcripts: Callable | None = None
    runs_in_transcript: Callable | None = None
    runs_for_pr: Callable | None = None
    is_headroom_go: Callable = machine_has_headroom
    classify_comments: Callable | None = None
    fetch_review_submit: Callable | None = None
    is_counted_pr: Callable | None = None


def default_runs_for_pr(run_values_folder):
    """The runs_for_pr reader over the run values the capture
    saved, as review_runs.Run values. A run saved before the
    store kept start has a start of None, and one saved before
    it kept the review id has a review id of None."""
    def runs_for_pr(*, pr):
        return [
            review_runs.Run(
                start=saved.get("start"), end=saved["end"],
                done_marker_found=not saved["no_done_marker"],
                catch_end=saved["end"], skill=saved.get("skill"),
                review_id=saved.get("review_id"))
            for saved in review_runs.pr_record(run_values_folder, pr["url"])]
    return runs_for_pr


def github_get(*, runner, path, sleep=time.sleep):
    """The body GitHub answers for path. runner(path) returns
    (HTTP status, parsed body) and is the only code that talks
    to GitHub, so a test drives any status with a fake runner.

    A 429 is asked again up to GITHUB_RATE_LIMIT_RETRIES more
    times; any other status but 200, or a 429 that never
    clears, raises SourceUnreadable like a 5xx."""
    for attempt in range(GITHUB_RATE_LIMIT_RETRIES + 1):
        status, body = runner(path)
        if status == HTTP_OK:
            return body
        if status != HTTP_RATE_LIMITED:
            break
        if attempt < GITHUB_RATE_LIMIT_RETRIES:
            sleep(GITHUB_RETRY_DELAY_SECONDS)
    raise SourceUnreadable(f"GitHub answered {status} for {path}")


def gh_runner(path, *, run=subprocess.run):
    """The real GitHub runner: (HTTP status, parsed body) of
    path, read through the gh CLI. A missing gh binary, or
    output that is not an HTTP response with a JSON body,
    raises SourceUnreadable. gh exits non-zero for a non-2xx
    answer but still prints it, so only the output is read."""
    try:
        completed = run(
            ["gh", "api", "--include", path],
            capture_output=True, text=True, check=False)
    except OSError as error:
        raise SourceUnreadable(f"gh could not run: {error}") from error
    head, separator, body_text = completed.stdout.partition(HTTP_HEAD_END)
    try:
        if not separator:
            raise ValueError("no HTTP head")
        return int(head.split()[1]), json.loads(body_text)
    except (ValueError, IndexError) as error:
        raise SourceUnreadable(
            f"gh printed no readable response for {path}") from error


def read_github_pages(*, runner, path, params, items_of=lambda body: body,
                      max_pages=None):
    """One list of items per page read, following pages until
    one returns fewer than GITHUB_PAGE_SIZE items or max_pages
    is reached."""
    pages = []
    page_numbers = itertools.count(1) if max_pages is None else range(1, max_pages + 1)
    for page_number in page_numbers:
        query = urlencode(
            {**params, "per_page": GITHUB_PAGE_SIZE, "page": page_number})
        pages.append(items_of(github_get(runner=runner, path=f"{path}?{query}")))
        if len(pages[-1]) < GITHUB_PAGE_SIZE:
            break
    return pages


def search_prs(*, repo, since, runner, login):
    """The repo's PRs the developer is involved in, updated
    since the checkpoint, from one paged search plus one pull
    read per hit for what the search does not carry."""
    qualifiers = [f"repo:{repo}", "is:pr", f"involves:{login}"]
    if since is not None:
        qualifiers.append(f"updated:>={utc_text(since)}")
    def items_within_cap(body):
        if body["total_count"] > GITHUB_SEARCH_RESULT_CAP:
            raise SourceUnreadable(
                f"search for {repo} matches {body['total_count']} PRs,"
                f" more than the {GITHUB_SEARCH_RESULT_CAP} a search"
                " returns")
        return body["items"]

    pages = read_github_pages(
        runner=runner, path="search/issues", params={"q": " ".join(qualifiers)},
        items_of=items_within_cap,
        max_pages=GITHUB_SEARCH_RESULT_CAP // GITHUB_PAGE_SIZE)
    found_prs = []
    for item in (item for page in pages for item in page):
        pull = github_get(runner=runner, path=f"repos/{repo}/pulls/{item['number']}")
        merged_text = pull["merged_at"]
        try:
            min_author_at = review_baseline.min_author_epoch(read_github_pages(
                runner=runner, path=f"repos/{repo}/pulls/{item['number']}/commits",
                params={}))
        except SourceUnreadable:
            min_author_at = None
        found_prs.append({
            "min_author_at": min_author_at,
            "url": item["html_url"], "number": item["number"],
            "merged_at": parse_ts(merged_text),
            "merged_sha": None if merged_text is None else pull["merge_commit_sha"],
            "state": pull["state"], "head_branch": pull["head"]["ref"],
            "repo": repo, "opened_at": parse_ts(pull["created_at"]),
            "closed_at": parse_ts(pull["closed_at"])})
    return found_prs


def comment_as_read(comment, *, is_review_comment):
    """A GitHub comment in the shape the counters read. Every
    judged field is None, which reads as undecided until a
    classifier fills them. A capture with no classifier fails
    its GitHub sources instead of counting these comments, so
    an undecided comment never reaches the store as a 0."""
    author_kind = (review_comment_catches.BOT_AUTHOR_KIND
                   if comment["user"]["type"] == GITHUB_BOT_USER_TYPE
                   else TEAMMATE_AUTHOR_KIND)
    judged = {name: None for name in (
        *review_session_catches.JUDGED_FIELDS, "code_pushed_at", "finding_outcome")}
    return {
        "id": comment["id"], "url": comment["html_url"], "body": comment["body"],
        "at": parse_ts(comment["created_at"]),
        "in_reply_to_id": comment.get("in_reply_to_id") if is_review_comment else None,
        "author_login": comment["user"]["login"], "author_kind": author_kind,
        **judged}


def owner_and_repo_of(pr):
    return "/".join(pr["url"].split("/")[3:5])


def fetch_comment_pages(*, pr, runner):
    """One list of comments per page read, review comments
    first and conversation comments after. A page GitHub cannot
    answer raises SourceUnreadable for the PR."""
    owner_and_repo = owner_and_repo_of(pr)
    endpoints = (
        (f"repos/{owner_and_repo}/pulls/{pr['number']}/comments", True),
        (f"repos/{owner_and_repo}/issues/{pr['number']}/comments", False))
    return [
        [comment_as_read(comment, is_review_comment=is_review_comment)
         for comment in page]
        for path, is_review_comment in endpoints
        for page in read_github_pages(runner=runner, path=path, params={})]


def fetch_review_submit(*, pr, review_id, runner):
    """The epoch GitHub gives as submitted_at for the PR's
    review with review_id, or None when GitHub lists no such
    review or it is still PENDING (a pending review has no
    submitted_at)."""
    pages = read_github_pages(
        runner=runner, path=f"repos/{owner_and_repo_of(pr)}"
        f"/pulls/{pr['number']}/reviews", params={})
    for review in (review for page in pages for review in page):
        if str(review["id"]) == str(review_id):
            return parse_ts(review["submitted_at"])
    return None


GitHubReaders = namedtuple(
    "GitHubReaders", "search_prs fetch_comment_pages fetch_review_submit")


def github_readers(*, runner=gh_runner, login=None):
    """The real search_prs, fetch_comment_pages and
    fetch_review_submit, all reading through runner. A login
    of None is looked up through runner on the first search,
    so no developer's login is committed."""
    looked_up = []

    def developer_login():
        if login is not None:
            return login
        if not looked_up:
            looked_up.append(github_get(runner=runner, path="user")["login"])
        return looked_up[0]

    return GitHubReaders(
        search_prs=lambda repo, since: search_prs(
            repo=repo, since=since, runner=runner, login=developer_login()),
        fetch_comment_pages=lambda pr: fetch_comment_pages(pr=pr, runner=runner),
        fetch_review_submit=lambda pr, run: None if run.review_id is None
        else fetch_review_submit(pr=pr, review_id=run.review_id, runner=runner))


def github_source(repo):
    """The name of a repo's GitHub event source."""
    return f"github:{repo}"


def read_last_success(pointers_folder):
    """Each source's last successful read, as {source: UTC
    datetime}. A source whose reads have all failed maps to
    None; a source the capture never tried has no entry."""
    path = Path(pointers_folder) / LAST_SUCCESS_FILE_NAME
    text = review_runs.learning_store().read_text_or_empty(path)
    saved = json.loads(text) if text else {}
    return {
        source: None if read_at is None else parse_utc_text(read_at)
        for source, read_at in saved.items()}


def write_last_success(pointers_folder, last_success):
    """Replace the timestamp file with {source: UTC time}; a
    source with no success yet is saved as null."""
    path = Path(pointers_folder) / LAST_SUCCESS_FILE_NAME
    saved = {
        source: None if read_at is None else utc_text(read_at)
        for source, read_at in last_success.items()}
    review_runs.learning_store().replace_whole_file(
        path, json.dumps(saved, sort_keys=True) + "\n")


def read_transcript_gaps(pointers_folder):
    """Each stretch of time whose transcripts the capture came
    too late to read, as (start, end) UTC datetimes, oldest
    first."""
    path = Path(pointers_folder) / TRANSCRIPT_GAPS_FILE_NAME
    text = review_runs.learning_store().read_text_or_empty(path)
    saved = json.loads(text) if text else []
    return [
        tuple(parse_utc_text(saved_gap[edge]) for edge in ("start", "end"))
        for saved_gap in saved]


def record_transcript_gap(*, pointers_folder, last_read_at, now):
    """Keep the stretch from the transcripts' last success to
    RETENTION_DAYS before now, when that last success is older
    than the retention period: the transcripts of that stretch
    are already pruned. The report needs it after this capture
    moves the last success to now, so it can show the values of
    every PR living in that stretch as unavailable, never 0."""
    gap_end = now - timedelta(days=RETENTION_DAYS)
    if last_read_at is None or last_read_at >= gap_end:
        return
    gaps = read_transcript_gaps(pointers_folder) + [(last_read_at, gap_end)]
    saved = [
        {edge: utc_text(moment)
         for edge, moment in zip(("start", "end"), gap)}
        for gap in gaps]
    review_runs.learning_store().replace_whole_file(
        Path(pointers_folder) / TRANSCRIPT_GAPS_FILE_NAME,
        json.dumps(saved) + "\n")


def escape_learnings(*, pr, pages, escape_urls):
    """One learning record per escaping comment: its exact
    words, the PR link and the PR's merged commit SHA."""
    escape_url_set = set(escape_urls)
    owner_and_repo = owner_and_repo_of(pr)
    catches_by_thread = {}
    learnings = []
    for page in pages:
        for comment in page:
            if comment["url"] not in escape_url_set:
                continue
            thread_root_id = comment.get("in_reply_to_id") or comment["id"]
            position = catches_by_thread.get(thread_root_id, 0) + 1
            catches_by_thread[thread_root_id] = position
            learnings.append({
                "proof_key": [f"gh:{owner_and_repo}:{thread_root_id}", position],
                "comment": comment["body"],
                "pr_url": pr["url"], "merged_sha": pr["merged_sha"]})
    return learnings


def count_comments(*, pr, pages, runs, fetch_review_submit):
    """The comment counts of one PR, or None when a comment
    page failed. A PR with a pr-review run settles its comments
    by whether GitHub shows that run's review as submitted; any
    other PR counts every page against the runs."""
    pr_review_runs = [run for run in runs if run.skill == PR_REVIEW_SKILL]
    if not pr_review_runs or any(page is None for page in pages):
        return review_comment_catches.count_comment_pages(
            pages, runs, pr["merged_at"])
    pr_review_run = max(pr_review_runs, key=lambda run: run.start)
    other_runs = [run for run in runs if run is not pr_review_run]
    comments = [comment for page in pages for comment in page]
    is_merged = pr["merged_at"] is not None
    return review_comment_catches.settle_unsubmitted_run_comments(
        comments, pr_review_run, other_runs, {
            "state": "merged" if is_merged else pr["state"],
            "merged_at": pr["merged_at"],
            "submitted_at": fetch_review_submit(pr=pr, run=pr_review_run)})


def count_pr_escapes(*, pr, fetch_comment_pages, runs_for_pr,
                     classify_comments, fetch_review_submit=None):
    """The PR as the store records it: its human-comment
    escapes, counted over every page of its comments once the
    classifier judged them, and the learning record of each.
    A PR settled through its pr-review run also records its
    no-review-run count."""
    pages = classify_comments(pr=pr, pages=fetch_comment_pages(pr=pr))
    counted = count_comments(
        pr=pr, pages=pages, runs=runs_for_pr(pr=pr),
        fetch_review_submit=fetch_review_submit or (lambda pr, run: None))
    if counted is None:
        raise SourceUnreadable(f"a comment page of {pr['url']} failed")
    counts = {"escapes": counted["escapes"]}
    if "min_author_at" in pr:
        if pr["min_author_at"] is None:
            raise SourceUnreadable(f"the commits of {pr['url']} could not be read")
        counts["min_author_at"] = datetime.fromtimestamp(
            pr["min_author_at"], timezone.utc).strftime(UTC_TIME_FORMAT)
    if "no_review_run" in counted:
        counts["no_review_run"] = counted["no_review_run"]
    return {
        "pr_url": pr["url"], "counts": counts,
        "learnings": escape_learnings(
            pr=pr, pages=pages, escape_urls=counted["pointers"])}


def search_repo_prs(*, repo, since, readers):
    """The repo's PRs updated since, or the repo's SourceFailure
    when the search cannot be read (GitHub authentication
    failing, say)."""
    try:
        return readers.search_prs(repo=repo, since=since)
    except SourceUnreadable as error:
        return SourceFailure(github_source(repo), [], str(error))


def count_found_prs(*, found_prs, readers):
    """The found PRs counted, and the URLs of those whose
    comments could not be read. An unreadable PR is left out
    of the counted PRs, so it has no count at all, never 0."""
    counted_prs = []
    unreadable_urls = []
    for pr in found_prs:
        if readers.is_counted_pr is not None and not readers.is_counted_pr(pr):
            continue
        try:
            counted_prs.append(count_pr_escapes(
                pr=pr, fetch_comment_pages=readers.fetch_comment_pages,
                runs_for_pr=readers.runs_for_pr,
                classify_comments=readers.classify_comments,
                fetch_review_submit=readers.fetch_review_submit))
        except SourceUnreadable:
            unreadable_urls.append(pr["url"])
    return counted_prs, unreadable_urls


def repo_of_cwd(cwd, *, run=subprocess.run):
    """owner/name of the folder's origin remote, or None when
    git cannot say, which leaves a run from that folder
    unlinked."""
    try:
        completed = run(
            ["git", "-C", str(cwd), "remote", "get-url", "origin"],
            capture_output=True, text=True, check=False)
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    segments = re.split(r"[/:]", completed.stdout.strip().removesuffix(".git"))
    owner_and_name = segments[-2:]
    return "/".join(owner_and_name) if all(owner_and_name) and len(owner_and_name) == 2 else None


def changed_transcripts(*, projects_folder, since):
    """The transcript files under projects_folder modified
    after since (all of them when since is None). A folder that
    cannot be read raises SourceUnreadable."""
    folder = Path(projects_folder)
    if not folder.is_dir():
        raise SourceUnreadable(f"{folder} is not a readable folder")
    try:
        return [
            path for path in sorted(folder.rglob("*.jsonl"))
            if since is None or datetime.fromtimestamp(
                path.stat().st_mtime, timezone.utc) > since]
    except OSError as error:
        raise SourceUnreadable(f"{folder} could not be read: {error}") from error


def record_texts(record):
    content = (record.get("message") or {}).get("content")
    return list(usage_report_core.iter_text_payloads(content))


def invocation_of(path, skill):
    """The transcript record that invokes skill, found the way
    review_runs.find_run finds the run's start; None when the
    skill never ran."""
    for record in usage_report_core.iter_records(path):
        if any(f"/{skill}" in text for text in record_texts(record)):
            return record
    return None


def last_record_time(path):
    times = [parse_ts(record.get("timestamp"))
             for record in usage_report_core.iter_records(path)]
    return max((moment for moment in times if moment is not None), default=None)


def repo_and_branch_of(invocation, repo_of_cwd):
    """The repo of the folder a run was invoked in and the
    branch it ran on; either is None when unknown."""
    cwd = invocation.get("cwd")
    repo = repo_of_cwd(cwd) if cwd else None
    return repo, invocation.get("gitBranch") or None


def pr_url_on_branch(*, repo, branch, run_end, prs):
    """The URL of the PR open on the repo's branch at run_end,
    or None. No reviewed commit is passed, so the by-commit
    link rule never matches here."""
    linked = review_run_links.link_run(
        {"repo": repo, "branch": branch, "end": run_end,
         "reviewed_commit": None, "commits": []},
        [{**pr, "commits": []} for pr in prs])
    return None if linked is None else linked["url"]


def linked_pr_url(*, skill, invocation, run_end, prs, repo_of_cwd):
    """The URL of the PR a review run belongs to, or None.

    A pr-review run links by the PR URL passed to it. Any other
    run links by branch, qualified by the repo of the folder it
    ran in, to the PR open on that branch at the run's end."""
    if skill == PR_REVIEW_SKILL:
        passed_urls = [match.group(0) for text in record_texts(invocation)
                       if (match := PR_URL_PATTERN.search(text))]
        if passed_urls:
            return passed_urls[0]
    repo, branch = repo_and_branch_of(invocation, repo_of_cwd)
    if not branch or repo is None:
        return None
    return pr_url_on_branch(
        repo=repo, branch=branch, run_end=run_end, prs=prs)


def skills_invoked(path):
    """The review skills the transcript invokes, in one pass, so
    a transcript that invokes none is parsed once, not once per
    skill."""
    invoked = set()
    for record in usage_report_core.iter_records(path):
        texts = list(record_texts(record))
        invoked.update(skill for skill in REVIEW_SKILLS
                       if any(f"/{skill}" in text for text in texts))
    return invoked


def runs_in_transcript(*, path, prs, repo_of_cwd):
    """The review runs the transcript holds, as the dicts
    review_runs.capture_run_values saves.

    A run no PR claims yet has pr_url None and carries its repo
    and branch, so a later capture can link it once its PR is
    found. A run with no known repo or branch is left out: no
    PR could ever claim it."""
    runs = []
    invoked = skills_invoked(path)
    for skill in (skill for skill in REVIEW_SKILLS if skill in invoked):
        found = review_runs.find_run(path, skill)
        if found.start is None:
            continue
        run_end = found.end if found.end is not None else last_record_time(path)
        if run_end is None:
            continue
        invocation = invocation_of(path, skill)
        run = {
            "pr_url": linked_pr_url(
                skill=skill, invocation=invocation, run_end=run_end,
                prs=prs, repo_of_cwd=repo_of_cwd),
            "transcript": str(path), "skill": skill,
            "start": found.start, "end": run_end}
        repo, branch = repo_and_branch_of(invocation, repo_of_cwd)
        if run["pr_url"] is not None:
            runs.append(run)
        elif repo is not None and branch:
            runs.append({**run, "repo": repo, "branch": branch})
    return runs


TranscriptReaders = namedtuple(
    "TranscriptReaders", "changed_transcripts runs_in_transcript")


def transcript_readers(*, projects_folder=DEFAULT_PROJECTS_FOLDER,
                       repo_of_cwd=repo_of_cwd):
    """The real changed_transcripts and runs_in_transcript over
    projects_folder; repo_of_cwd maps a transcript's folder to
    its repo."""
    return TranscriptReaders(
        changed_transcripts=lambda since: changed_transcripts(
            projects_folder=projects_folder, since=since),
        runs_in_transcript=lambda path, prs: runs_in_transcript(
            path=path, prs=prs, repo_of_cwd=repo_of_cwd))


def read_unlinked_runs(run_values_folder):
    """The runs no PR claims yet, by transcript and skill."""
    text = review_runs.learning_store().read_text_or_empty(
        Path(run_values_folder) / UNLINKED_RUNS_FILE_NAME)
    return json.loads(text) if text else {}


def write_unlinked_runs(run_values_folder, unlinked_runs):
    review_runs.learning_store().replace_whole_file(
        Path(run_values_folder) / UNLINKED_RUNS_FILE_NAME,
        json.dumps(unlinked_runs, sort_keys=True) + "\n")


def link_kept_runs(run_values_folder, prs):
    """Save the values of every kept run a found PR now claims,
    under that PR, and stop keeping it; the rest stay kept."""
    kept_runs = read_unlinked_runs(run_values_folder)
    still_unlinked = {}
    for key, run in kept_runs.items():
        pr_url = pr_url_on_branch(
            repo=run["repo"], branch=run["branch"],
            run_end=run["end"], prs=prs)
        if pr_url is None:
            still_unlinked[key] = run
        else:
            review_runs.capture_run_values(run_values_folder, pr_url, [run])
    if still_unlinked != kept_runs:
        write_unlinked_runs(run_values_folder, still_unlinked)


def save_transcript_runs(*, path, run_values_folder, runs_in_transcript, prs):
    """Save the values of every review run the transcript holds
    under the PR each run belongs to, and keep each run no PR
    claims yet, so a later capture can link it."""
    runs_by_pr = {}
    unlinked_runs = {}
    for run in runs_in_transcript(path=path, prs=prs):
        if run["pr_url"] is None:
            unlinked_runs[f"{run['transcript']}:{run['skill']}"] = run
        else:
            runs_by_pr.setdefault(run["pr_url"], []).append(run)
    for pr_url, runs in runs_by_pr.items():
        review_runs.capture_run_values(run_values_folder, pr_url, runs)
    if unlinked_runs:
        write_unlinked_runs(run_values_folder, {
            **read_unlinked_runs(run_values_folder), **unlinked_runs})


def append_capture_log(learning_folder, message, now):
    """Append the failure message to the capture log of the
    UTC day of now, one file per day so the store's prune
    covers it."""
    day = now.astimezone(timezone.utc)
    log_path = Path(learning_folder) / f"capture-{day:%Y-%m-%d}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    stamped_lines = "".join(
        f"{utc_text(day)} {line}\n"
        for line in message.splitlines())
    with open(log_path, "a", encoding="utf-8") as log_file:
        log_file.write(stamped_lines)


def learning_folder_of(stores):
    return stores.learning_folder or (
        Path(stores.pointers_folder)
        / review_runs.learning_store().LEARNING_FOLDER_NAME)


def prune_learning_folder(learning_folder, now):
    """Delete the day files and capture logs in the learning
    folder last written over RETENTION_DAYS before now.

    Returns one warning line per file that could not be deleted.
    A folder not yet made holds nothing to prune."""
    if not Path(learning_folder).is_dir():
        return []
    failed_deletes = review_runs.learning_store().prune_day_files(
        learning_folder, now=now)
    return [f"{path} could not be deleted: {error}"
            for path, error in failed_deletes]


def read_changed_transcripts(readers, last_success):
    """The transcripts changed since the transcripts source's
    last success, and its failure when they cannot be read."""
    try:
        return readers.changed_transcripts(
            since=last_success.get(TRANSCRIPTS_SOURCE)), []
    except SourceUnreadable as error:
        return [], [SourceFailure(TRANSCRIPTS_SOURCE, [], str(error))]


def search_repos_and_save_runs(*, stores, repos, last_success, changed,
                               readers):
    """Search every repo's PRs, then save the run values of
    every changed transcript, linking each run to the PRs
    found; all while holding the store lock, so a PR counted
    afterwards sees them. Saving again is idempotent: each
    run is keyed by its transcript and skill.

    Returns the found PRs by repo (the repo's SourceFailure for
    a repo whose search failed). Every repo is searched, even
    with no classifier, because linking a run needs the PRs
    but not their comment counts. Returns None, searching and
    saving nothing, when another capture holds the lock."""
    with review_runs.learning_store().locked(
            stores.pointers_folder, wait=False) as is_lock_held:
        if not is_lock_held:
            return None
        found_by_repo = {
            repo: search_repo_prs(
                repo=repo, since=last_success.get(github_source(repo)),
                readers=readers)
            for repo in repos}
        found_prs = [pr for found in found_by_repo.values()
                     if not isinstance(found, SourceFailure) for pr in found]
        for path in changed:
            save_transcript_runs(
                path=path, run_values_folder=stores.run_values_folder,
                runs_in_transcript=readers.runs_in_transcript, prs=found_prs)
        link_kept_runs(stores.run_values_folder, found_prs)
    return found_by_repo


def count_searched_repos(*, repos, found_by_repo, readers):
    """The counted PRs of every searched repo, and one failure
    per source that could not be read."""
    counted_prs = []
    failures = []
    for repo in repos:
        source = github_source(repo)
        if readers.classify_comments is None:
            failures.append(SourceFailure(source, [], NO_CLASSIFIER_REASON))
        elif isinstance(found_by_repo[repo], SourceFailure):
            failures.append(found_by_repo[repo])
        else:
            repo_prs, unreadable_urls = count_found_prs(
                found_prs=found_by_repo[repo], readers=readers)
            counted_prs.extend(repo_prs)
            if unreadable_urls:
                failures.append(SourceFailure(source, unreadable_urls))
    return counted_prs, failures


def with_default_readers(readers, run_values_folder):
    """readers with each reader left None replaced by its real
    default."""
    transcripts = transcript_readers()
    return readers._replace(
        runs_for_pr=readers.runs_for_pr or default_runs_for_pr(run_values_folder),
        changed_transcripts=(
            readers.changed_transcripts or transcripts.changed_transcripts),
        runs_in_transcript=(
            readers.runs_in_transcript or transcripts.runs_in_transcript))


def run_capture(*, repos, stores, readers, now=None):
    """Read each source's activity since its last success, store
    the counts, then advance every source that was read.

    since is None for a source never read. With no headroom on
    the machine it reads nothing, logs nothing and moves no
    last success: the next capture reads the same activity."""
    if not readers.is_headroom_go():
        return CaptureResult(failures=[])
    now = now or datetime.now(timezone.utc)
    readers = with_default_readers(readers, stores.run_values_folder)
    learning_folder = learning_folder_of(stores)
    prune_warnings = prune_learning_folder(learning_folder, now)
    last_success = read_last_success(stores.pointers_folder)
    changed, transcript_failures = read_changed_transcripts(
        readers, last_success)
    found_by_repo = search_repos_and_save_runs(
        stores=stores, repos=repos, last_success=last_success,
        changed=changed, readers=readers)
    if found_by_repo is None:
        # Another capture holds the store lock and reads these
        # PRs and transcripts itself, so nothing is saved and
        # no checkpoint moves.
        return CaptureResult(failures=[])
    counted_prs, failures = count_searched_repos(
        repos=repos, found_by_repo=found_by_repo, readers=readers)
    failures.extend(transcript_failures)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        is_stored = review_runs.learning_store().capture(
            counts_path=stores.counts_path,
            pointers_folder=stores.pointers_folder,
            learning_folder=learning_folder,
            prs=counted_prs, now=now)
    capture_warnings = prune_warnings + [
        str(warning.message) for warning in caught]
    if not is_stored:
        # Another capture took the store lock after the run
        # values were saved, and reads these PRs itself.
        return CaptureResult(failures=[])
    failed_sources = {failure.source for failure in failures}

    # A failed repo search leaves the runs read meanwhile with
    # no PR to link to, so those transcripts are read again.
    unread_sources = failed_sources | (
        {TRANSCRIPTS_SOURCE} if any(
            isinstance(found, SourceFailure)
            for found in found_by_repo.values()) else set())
    if TRANSCRIPTS_SOURCE not in unread_sources:
        record_transcript_gap(
            pointers_folder=stores.pointers_folder,
            last_read_at=last_success.get(TRANSCRIPTS_SOURCE), now=now)
    read_sources = [github_source(repo) for repo in repos]
    read_sources.append(TRANSCRIPTS_SOURCE)
    never_read_sources = [
        github_source(repo) for repo in repos
        if github_source(repo) in failed_sources
        and github_source(repo) not in last_success]
    newly_read_sources = [
        source for source in read_sources if source not in unread_sources]
    updated_success = dict.fromkeys(never_read_sources)
    updated_success.update(last_success)
    updated_success.update(dict.fromkeys(newly_read_sources, now))
    write_last_success(stores.pointers_folder, updated_success)
    result = CaptureResult(failures=failures, warnings=capture_warnings)
    if failures or capture_warnings:
        append_capture_log(learning_folder, result.message, now)
    return result


def read_repo_list(path):
    """The owner/name lines of the repo list at path, skipping
    blank and # lines; None when the file is missing."""
    try:
        lines = Path(path).read_text().splitlines()
    except FileNotFoundError:
        return None
    stripped = [line.strip() for line in lines]
    return [line for line in stripped
            if line and not line.startswith("#")]


def default_readers():
    """The real GitHub readers, with no comment classifier."""
    github = github_readers()
    return Readers(
        search_prs=github.search_prs,
        fetch_comment_pages=github.fetch_comment_pages,
        fetch_review_submit=github.fetch_review_submit)


def main(argv=None, *, stores=None, readers=None, repos_path=None,
         now=None):
    """Run the capture over the repos the repo list names and
    print what could not be read; returns the exit code. The
    keyword arguments are for tests; each defaults to the real
    store, readers, list and clock."""
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    stores = stores or default_stores()
    repos_path = repos_path or (
        Path(stores.pointers_folder) / REPO_LIST_FILE_NAME)
    repos = read_repo_list(repos_path)
    lines = []
    if repos is None:
        lines.append(f"warning: no repo list at {repos_path}; "
                     "reading transcripts only")
        repos = []
    result = run_capture(
        repos=repos, stores=stores, readers=readers or default_readers(),
        now=now)
    lines.append(result.message)
    output = "\n".join(line for line in lines if line)
    if output:
        print(output)
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
