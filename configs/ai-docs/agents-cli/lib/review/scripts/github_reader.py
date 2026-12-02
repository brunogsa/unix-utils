"""
github_reader.py - the capture's GitHub readers.

capture-review-measures.py injects these readers into its
run, so the paging, retry and comment-shaping rules live
apart from the capture's counting and run loop.
"""

import importlib
import itertools
import json
import re
import subprocess
import sys
import time
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))

review_baseline = importlib.import_module("review_baseline")
review_comment_catches = importlib.import_module("review_comment_catches")
review_session_catches = importlib.import_module("review_session_catches")
usage_report_core = importlib.import_module("usage_report_core")
parse_ts = usage_report_core.parse_ts

UTC_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
HTTP_OK = 200
HTTP_RATE_LIMITED = 429
GITHUB_RATE_LIMIT_RETRIES = 3
GITHUB_RETRY_DELAY_SECONDS = 2
GITHUB_READ_TIMEOUT_SECONDS = 60
HTTP_HEAD_END = "\n\n"
GITHUB_PAGE_SIZE = 100
GITHUB_SEARCH_RESULT_CAP = 1000
GITHUB_BOT_USER_TYPE = "Bot"
TEAMMATE_AUTHOR_KIND = "teammate"


class SourceUnreadable(Exception):
    """An injected reader raises this when its source still
    cannot be read after the reader's own retries."""


def utc_text(moment):
    """The moment as UTC text in UTC_TIME_FORMAT."""
    return moment.astimezone(timezone.utc).strftime(UTC_TIME_FORMAT)


def parse_utc_text(text):
    """The UTC datetime a UTC_TIME_FORMAT text names."""
    return datetime.strptime(text, UTC_TIME_FORMAT).replace(
        tzinfo=timezone.utc)


def github_get(*, runner, path, sleep=time.sleep):
    """The body GitHub answers for path. runner(path) returns
    (HTTP status, parsed body) and is the only code that talks
    to GitHub, so a test drives any status with a fake runner.

    A 429 is asked again up to GITHUB_RATE_LIMIT_RETRIES more
    times; any other status but 200, or a 429 that never
    clears, raises SourceUnreadable like a 5xx."""
    status = None
    for attempt in range(GITHUB_RATE_LIMIT_RETRIES + 1):
        status, body = runner(path)
        if status == HTTP_OK:
            return body
        if status != HTTP_RATE_LIMITED:
            break
        if attempt < GITHUB_RATE_LIMIT_RETRIES:
            sleep(GITHUB_RETRY_DELAY_SECONDS)
    raise SourceUnreadable(f"GitHub answered {status} for {path}")


def run_gh_with_one_retry(command, *, run):
    """The completed gh run of command, run again once when the
    first run exceeds GITHUB_READ_TIMEOUT_SECONDS; a second
    timeout propagates as subprocess.TimeoutExpired."""
    try:
        return run(command, capture_output=True, text=True, check=False,
                   timeout=GITHUB_READ_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return run(command, capture_output=True, text=True, check=False,
                   timeout=GITHUB_READ_TIMEOUT_SECONDS)


def gh_runner(path, *, run=subprocess.run):
    """The real GitHub runner: (HTTP status, parsed body) of
    path, read through the gh CLI. A missing gh binary, a gh
    that times out twice, or output that is not an HTTP
    response with a JSON body, raises SourceUnreadable. gh
    exits non-zero for a non-2xx answer but still prints it,
    so only the output is read. The head ends at the first
    blank line, whether gh's CRLF line ends survive or text
    mode has already turned them into LF."""
    try:
        completed = run_gh_with_one_retry(
            ["gh", "api", "--include", path], run=run)
    except subprocess.TimeoutExpired as error:
        raise SourceUnreadable(
            f"gh timed out after {GITHUB_READ_TIMEOUT_SECONDS}s twice "
            f"for {path}") from error
    except OSError as error:
        raise SourceUnreadable(f"gh could not run: {error}") from error
    stdout = completed.stdout.replace("\r\n", "\n")
    head, separator, body_text = stdout.partition(HTTP_HEAD_END)
    try:
        if not separator:
            raise ValueError("no HTTP head")
        return int(head.split()[1]), json.loads(body_text)
    except (ValueError, IndexError) as error:
        raise SourceUnreadable(
            f"gh printed no readable response for {path}") from error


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
            commit_pages = read_github_pages(
                runner=runner, path=f"repos/{repo}/pulls/{item['number']}/commits",
                params={})
            min_author_at = review_baseline.min_author_epoch(commit_pages)
            commit_shas = [commit["sha"] for page in commit_pages for commit in page]
        except SourceUnreadable:
            min_author_at = None
            commit_shas = None
        found_prs.append({
            "min_author_at": min_author_at,
            "commit_shas": commit_shas,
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
        "path": comment.get("path"),
        "cited_line": cited_line_of(comment.get("diff_hunk")),
        **judged}


def cited_line_of(diff_hunk):
    """The line a review comment sits on: the last line of its
    diff hunk, without the leading +, - or space marker. None
    for a comment with no hunk (a conversation comment)."""
    if not diff_hunk:
        return None
    return diff_hunk.splitlines()[-1][1:]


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


def pr_reviews_path(pr):
    return f"repos/{owner_and_repo_of(pr)}/pulls/{pr['number']}/reviews"


def fetch_review_submit(*, pr, review_id, runner):
    """The epoch GitHub gives as submitted_at for the PR's
    review with review_id, or None when GitHub lists no such
    review or it is still PENDING (a pending review has no
    submitted_at)."""
    pages = read_github_pages(
        runner=runner, path=pr_reviews_path(pr), params={})
    for review in (review for page in pages for review in page):
        if str(review["id"]) == str(review_id):
            return parse_ts(review.get("submitted_at"))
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
