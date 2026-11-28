"""Classify a merge-time or CI catch as an injected defect.

Importable module, not a CLI. A catch carries the commit that
fixed it. A behavior-changing fix charges one injected defect to
each other run that wrote the lines it changed, through
defect_blame. The run that made the fix is never charged for it.
"""
import importlib
from collections import Counter, namedtuple
from datetime import datetime, timedelta, timezone

defect_blame = importlib.import_module("defect_blame")
github_reader = importlib.import_module("github_reader")
review_comment_catches = importlib.import_module("review_comment_catches")
review_runs = importlib.import_module("review_runs")

Catch = namedtuple(
    "Catch",
    "fix behavior_changing failure caught_at proposed_change cited_lines",
    defaults=(None, None, None, None))
CiFailure = namedtuple("CiFailure",
                       "words pr_url failing_sha check_run_ids")


# GitHub's run list filters on creation time only, so the read
# starts this long before the checkpoint to reach a run that
# began earlier and ended after it. A longer run is missed.
LONGEST_CI_RUN = timedelta(days=1)

SkippedFinding = namedtuple(
    "SkippedFinding",
    "path first_line last_line behavior_changing caught_at",
    defaults=(None,))


def read_failed_check_runs(*, repo, since, runner):
    """The CI failures of failed workflow runs last updated at
    or after the checkpoint, counted once per linked PR.

    The run list is queried on creation time, starting
    LONGEST_CI_RUN before the checkpoint, and a run is kept
    only when its `updated_at` is at or after the checkpoint.
    A failed run with no linked PR yields nothing.

    The repo's failed runs are listed once, paged, and each
    failed run's jobs are read once, since a job's id is its
    check run id. No PR is read, so the reads grow with the
    runs that ended since `since`, never with the number of PRs.
    The reads are plain calls the caller runs after the session
    start, never inside it."""
    pages = github_reader.read_github_pages(
        runner=runner, path=f"repos/{repo}/actions/runs",
        params={"status": "failure",
                "created": ">=" + github_reader.utc_text(
                    since - LONGEST_CI_RUN)},
        items_of=lambda body: body["workflow_runs"])
    ended_since = [
        run for page in pages for run in page
        if github_reader.parse_utc_text(run["updated_at"]) >= since]
    failures = []
    for run in ended_since:
        job_pages = github_reader.read_github_pages(
            runner=runner,
            path=f"repos/{repo}/actions/runs/{run['id']}/jobs",
            params={}, items_of=lambda body: body["jobs"])
        failed_job_ids = [
            job["id"] for page in job_pages for job in page
            if job["conclusion"] == "failure"]
        for pull in run["pull_requests"]:
            failures.append({
                "pr_number": pull["number"],
                "failing_sha": run["head_sha"],
                "check_run_ids": failed_job_ids})
    return failures


def is_caught_before_merge(caught_at, merged_at):
    """Whether a catch counts at the merge capture.

    Both times are compared in UTC at whole-second precision,
    since GitHub reports the merge to the second. A catch in
    the merge's own second counts as before it. With no catch
    or merge time given, no cut-off applies and it counts."""
    if caught_at is None or merged_at is None:
        return True
    caught = datetime.fromisoformat(caught_at).astimezone(timezone.utc)
    return caught.replace(microsecond=0) <= merged_at.replace(
        microsecond=0)


def failure_record(failure, charges):
    """The learning record of a CI failure: its content and the
    skill of each run the fix charges."""
    skills = {run.skill for run in charges
              if isinstance(run, defect_blame.RunKey)}
    return {
        "failure": failure.words, "pr_url": failure.pr_url,
        "failing_sha": failure.failing_sha,
        "check_run_ids": list(failure.check_run_ids),
        "skills": sorted(skills)}


def settle_catch(repo_root, catch, learning_folder=None, now=None,
                 merged_at=None, merge_recorded=False):
    """The injected-defect charges the catch settles.

    A fix that does not change behavior settles nothing. A CI
    failure's fix also appends one learning record, however many
    runs it charges, unless the PR's merge record is already
    written (`merge_recorded`).

    That record is final, so a repeat capture appends nothing.
    A capture retried after a crash before the merge record
    appends again, with the same check run ids."""
    if not catch.behavior_changing or catch.fix is None:
        return Counter()
    if not is_caught_before_merge(catch.caught_at, merged_at):
        return Counter()
    own_run = defect_blame.read_run(repo_root, catch.fix)
    charges = Counter({
        run: count
        for run, count in defect_blame.charge_fix(
            repo_root, catch.fix).items()
        if run != own_run})
    appends_record = (catch.failure and learning_folder and charges
                      and not merge_recorded)
    if appends_record:
        review_runs.learning_store().append_record(
            learning_folder, failure_record(catch.failure, charges),
            now=now)
    return charges


def settle_catches(repo_root, catches, learning_folder=None, now=None,
                   merged_at=None):
    """The charges of several catches, one per charged run for
    each fix, however many catches that fix resolves."""
    total = Counter()
    settled_fixes = set()
    for catch in catches:
        if catch.fix in settled_fixes:
            continue
        charges = settle_catch(
            repo_root, catch, learning_folder=learning_folder, now=now,
            merged_at=merged_at)
        if charges:
            settled_fixes.add(catch.fix)
        total += charges
    return total


def unclassified_runs(repo_root, catches, merged_at=None):
    """The runs a fix would charge, for catches the
    behavior-change test could not classify (`behavior_changing`
    is None).

    These are listed apart from the counted defects and never
    counted, so an unjudged catch is not read as no defect."""
    as_if_behavior_changing = [
        catch._replace(behavior_changing=True) for catch in catches
        if catch.behavior_changing is None]
    return settle_catches(
        repo_root, as_if_behavior_changing, merged_at=merged_at)


def unclassified_catches(catches, merged_at=None):
    """The pre-merge catches with no fix, no proposed change and
    no cited lines, so nothing says which run to blame.

    The listing is final: the catch settles no count, and a
    follow-up fix after the merge is a post-merge catch, which
    settles nothing either."""
    return [
        catch for catch in catches
        if catch.fix is None and catch.behavior_changing is None
        and not catch.proposed_change and not catch.cited_lines
        and is_caught_before_merge(catch.caught_at, merged_at)]


def settle_skipped_finding(repo_root, finding, revision="HEAD",
                           merged_at=None):
    """The charges a skipped, valid finding settles.

    A skipped finding has no fix diff, so each run that wrote
    the cited lines at `revision` is charged once. A finding
    whose proposed change alters no behavior settles nothing."""
    if not finding.behavior_changing:
        return Counter()
    if not is_caught_before_merge(finding.caught_at, merged_at):
        return Counter()
    writers = defect_blame.read_writers(
        repo_root, revision, finding.path, finding.first_line,
        finding.last_line)
    return Counter(writers)


def settle_comment_finding(repo_root, comment, finding, replies,
                           revision="HEAD", merged_at=None):
    """The charges a PR comment's finding settles.

    A teammate's comment charges only when the latest traced
    reply to it is APPLIED or a deferral. A finding that ends
    INVALID, a SKIPPED that is no deferral, or has no outcome
    settles nothing, even with a behavior-changing proposal.
    A bot comment is no address-skill finding, so no outcome
    gates it."""
    if comment["author_kind"] != review_comment_catches.BOT_AUTHOR_KIND:
        reply = review_comment_catches.latest_traced_reply(
            comment, replies)
        if reply is None or not (
                review_comment_catches.is_counting_outcome(reply)):
            return Counter()
    return settle_skipped_finding(
        repo_root, finding, revision=revision, merged_at=merged_at)
