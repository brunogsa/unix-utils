"""Count a PR's human comments as escapes of its review runs."""

import re
import unicodedata

import review_run_links
import review_session_catches


AI_AUTHOR_KIND = "ai"
BOT_AUTHOR_KIND = "bot"
NON_HUMAN_AUTHOR_KINDS = (AI_AUTHOR_KIND, BOT_AUTHOR_KIND)
INVALID_OUTCOME = "INVALID"
APPLIED_OUTCOME = "APPLIED"
SKIPPED_OUTCOME = "SKIPPED"
MAX_ACK_WORDS = 4
PR_REVIEW_FOOTER = "gerado por IA, revisado pelo usuário"
ADDRESS_SKILL_SIGNATURES = (
    "_via Claude Code (`address-pr-comments",
    "_via Codex (`address-pr-comments",
)
AI_MARKS = (PR_REVIEW_FOOTER, *ADDRESS_SKILL_SIGNATURES)
RE_PREFIX = re.compile(r"^@\S+ re: \S+ - ")


def nfc_body(comment):
    return unicodedata.normalize("NFC", comment.get("body", ""))


def carries_pr_review_footer(comment):
    """True when the comment's body holds the footer pr-review
    appends. The body is NFC-normalized first, so a footer whose
    accented letter arrives decomposed still matches."""
    return PR_REVIEW_FOOTER in nfc_body(comment)


def carries_ai_mark(comment):
    """True when the comment's body holds a mark an AI skill
    appends, whoever posted it.

    The signature is matched up to its skill name, so the plain
    form and the --auto form both match."""
    body = nfc_body(comment)
    return any(mark in body for mark in AI_MARKS)


def is_human_comment(comment):
    return (comment["author_kind"] not in NON_HUMAN_AUTHOR_KINDS
            and not carries_ai_mark(comment))


def runs_judging(comment, runs):
    """A comment added to pr-review's pending review is judged
    against the run's own end: the review's submit time, the
    run's catch_end, comes after the comment was written."""
    if not comment.get("in_pending_review", False):
        return runs
    return [run._replace(catch_end=run.end) for run in runs]


def is_human_only_comment(comment):
    """A human comment that repeats no AI finding."""
    return (is_human_comment(comment)
            and not comment.get("matches_ai_finding", False))


def count_undecided_human_comments(pages):
    """How many human comments across the pages have a judged
    field the classifier left None. Each one may be an escape
    that no count can show, so a PR keeps this number."""
    return sum(
        1 for page in pages for comment in page
        if is_human_comment(comment)
        and any(comment.get(name, False) is None
                for name in review_session_catches.JUDGED_FIELDS))


def is_escaping_comment(comment, runs, merged_at):
    return (is_human_only_comment(comment)
            and review_session_catches.is_caught_after_review(
                comment, runs_judging(comment, runs), merged_at)
            and not review_session_catches.is_undecided(comment)
            and review_session_catches.is_escape(comment))


def invalid_ai_findings(findings):
    """The AI findings an address skill's judge ended
    INVALID."""
    return [finding for finding in findings
            if not is_human_comment(finding)
            and finding["finding_outcome"] == INVALID_OUTCOME]


def count_invalid_suggestions(findings):
    """Invalid suggestions per review skill on a PR.

    Each finding is a comment dict plus run_skill, the review
    skill that owns the run that raised it. Only an AI finding
    an address skill's judge ended INVALID counts: a human
    comment's INVALID record, or a finding with no outcome,
    counts nowhere. A record with no evidence below it still
    counts."""
    invalid_by_skill = {}
    for finding in invalid_ai_findings(findings):
        skill = finding["run_skill"]
        invalid_by_skill[skill] = invalid_by_skill.get(skill, 0) + 1
    return invalid_by_skill


def invalid_without_evidence(findings):
    """The url of each counted INVALID record with no evidence
    below it, so the report flags it "no evidence"."""
    return [finding["url"] for finding in invalid_ai_findings(findings)
            if not finding.get("evidence")]


def link_invalid_records(findings, prs):
    """Group each counted INVALID record under the PR its
    raising run links to.

    A finding's run dict (repo, branch, end, reviewed_commit)
    goes through review_run_links.link_run. A record whose run
    links to no PR yet stays in unlinked, as its url, and counts
    in no rate; the next call, once a PR is open on its branch
    at the run's end, links it.
    linked maps a PR's url to its findings."""
    linked = {}
    unlinked = []
    for finding in invalid_ai_findings(findings):
        pr = review_run_links.link_run(finding["run"], prs)
        if pr is None:
            unlinked.append(finding["url"])
        else:
            linked.setdefault(pr["url"], []).append(finding)
    return {"linked": linked, "unlinked": unlinked}


def one_per_bug(escaping):
    """Keep the first escaping comment of each bug.

    Two comments carrying an equal proof key (finding_id,
    catch_position) report the same bug. A comment with no
    finding_id names no bug, so it stays on its own."""
    seen_keys = set()
    kept = []
    for comment in escaping:
        if comment.get("finding_id") is None:
            kept.append(comment)
            continue
        key = (comment["finding_id"], comment.get("catch_position"))
        if key not in seen_keys:
            seen_keys.add(key)
            kept.append(comment)
    return kept


def is_submitted_as_of_merge(pr):
    """True when the pr-review review was submitted by the
    merge. A submit after the merge, even one the first capture
    after the merge already sees, does not count."""
    submitted_at = pr.get("submitted_at")
    merged_at = pr.get("merged_at")
    return submitted_at is not None and (
        merged_at is None or submitted_at <= merged_at)


def held_or_unreviewed_comments(comments, pr_review_run, other_runs, merged_at):
    """Human behavior comments posted after the unsubmitted
    pr-review run started that no other run said done before."""
    after_run_started = [
        comment for comment in comments
        if is_human_only_comment(comment)
        and comment["at"] >= pr_review_run.start]
    return [
        comment for comment in after_run_started
        if review_session_catches.is_no_review_run_catch(
            comment, other_runs, merged_at)]


def settle_unsubmitted_run_comments(comments, pr_review_run, other_runs, pr):
    """Settle a PR's comments against its pr-review run by the
    PR's state: pr is a dict with state ("open", "closed" or
    "merged"), merged_at and submitted_at (both optional).

    A review submitted by the merge, or by now on an open PR,
    makes the run in progress until that submit, so the usual
    escape count applies. Otherwise the run is no known run:
    a closed PR enters no count, an open one holds such a
    comment (held, in no count), a merged one counts it in
    no_review_run. pr_review_in_denominator says whether the
    PR enters pr-review's escape rate."""
    merged_at = pr.get("merged_at")
    settled = {"held": [], "no_review_run": 0, "escapes": 0,
               "pointers": [], "pr_review_in_denominator": False}
    if pr["state"] == "closed":
        return settled
    if is_submitted_as_of_merge(pr):
        submitted_run = pr_review_run._replace(
            catch_end=pr["submitted_at"])
        runs = [submitted_run, *other_runs]
        settled.update(count_comment_catches(comments, runs, merged_at))
        settled["pr_review_in_denominator"] = True
        return settled
    unreviewed = held_or_unreviewed_comments(
        comments, pr_review_run, other_runs, merged_at)
    if pr["state"] == "open":
        settled["held"] = [comment["url"] for comment in unreviewed]
    else:
        settled["no_review_run"] = len(unreviewed)
    return settled


def count_comment_catches(comments, runs, merged_at):
    """Escapes among a PR's human comments, with each one's URL.

    Each comment is a catch dict (see review_session_catches)
    plus its url. An agent judges the fields; this function
    only counts a comment posted after a run said done and
    before the merge, once per bug. pointers lists the url of
    every escape, in comment order."""
    escaping = one_per_bug([
        comment for comment in comments
        if is_escaping_comment(comment, runs, merged_at)])
    return {
        "escapes": len(escaping),
        "pointers": [comment["url"] for comment in escaping],
    }


def latest_traced_reply(comment, replies):
    """The latest reply whose trace names this comment, or None.

    A reply is a dict with names (the url of the comment its
    address-pr-comments trace answers), at, outcome (APPLIED,
    SKIPPED or INVALID) and deferral (True for a SKIPPED that
    is a deferral; absent reads False). A reply naming another
    comment gives this one nothing."""
    naming = [reply for reply in replies
              if reply.get("names") == comment["url"]]
    return max(naming, key=lambda reply: reply["at"], default=None)


def is_counting_outcome(reply):
    """APPLIED and a deferral count; INVALID and any other
    SKIPPED count nowhere."""
    return (reply["outcome"] == APPLIED_OUTCOME
            or (reply["outcome"] == SKIPPED_OUTCOME
                and reply.get("deferral", False)))


def apply_reply_candidates(comment, replies, comments=()):
    """The signed address-pr-comments replies that may be the
    comment's Apply reply, earliest first.

    The first signed reply posted after the comment on its
    inline thread always qualifies. In a thread someone else
    opened, each later signed reply qualifies too, until a
    comment by anyone but the developer follows the first one;
    a thread the developer opened keeps the first reply alone.

    A comment is a dict whose author_kind is developer for the
    developer's own and thread names its inline thread; the
    thread's opener is its earliest comment in comments, and a
    thread with no comments listed counts as opened by the
    comment itself. A comment with no thread (a review body or
    conversation comment) has instead the signed reply whose
    body starts `@<author_login> re: <comment url> - `;
    author_login is a key of that comment. A reply is a dict
    with at and body, plus thread when it answers an inline
    thread; a developer's note carries no signature, so no
    reply here."""
    signed_after = sorted(
        (reply for reply in replies
         if answers_comment(reply, comment)
         and reply["at"] > comment["at"]
         and any(signature in reply["body"]
                 for signature in ADDRESS_SKILL_SIGNATURES)),
        key=lambda reply: reply["at"])
    if not signed_after or comment.get("thread") is None:
        return signed_after[:1]
    thread_comments = [
        other for other in [comment, *comments]
        if other.get("thread") == comment["thread"]]
    opener = min(thread_comments, key=lambda other: other["at"])
    if opener["author_kind"] == "developer":
        return signed_after[:1]
    first_reply_at = signed_after[0]["at"]
    stops_at = min(
        (other["at"] for other in thread_comments
         if other["author_kind"] != "developer"
         and other["at"] > first_reply_at),
        default=None)
    return [reply for reply in signed_after
            if stops_at is None or reply["at"] < stops_at]


def answers_comment(reply, comment):
    """True when the reply sits on the comment's inline
    thread; for a comment with no thread, when it starts
    with that comment's re: prefix."""
    if comment.get("thread") is not None:
        return reply.get("thread") == comment["thread"]
    prefix = f"@{comment.get('author_login')} re: {comment['url']} - "
    return reply.get("body", "").startswith(prefix)


def opens_with_commit_url(reply, pr_url):
    """True when the reply opens with a commit URL of the PR,
    after an ack of at most four words, reading the text after
    a leading `@<author> re: <comment url> - ` prefix."""
    words = RE_PREFIX.sub("", reply["body"]).split()
    url_positions = [position for position, word in enumerate(words)
                     if word.startswith("http")]
    return (bool(url_positions)
            and url_positions[0] <= MAX_ACK_WORDS
            and words[url_positions[0]].startswith(f"{pr_url}/commits/"))


def counts_by_outcome(comment, replies, pr_url, comments=()):
    """A comment with a traced reply counts by that reply's
    outcome. One with none is APPLIED only when the commit-URL
    rule holds for one of its Apply reply candidates, which
    needs pr_url; comments are the PR's, for thread openers."""
    traced = latest_traced_reply(comment, replies)
    if traced is not None:
        return is_counting_outcome(traced)
    return pr_url is not None and any(
        opens_with_commit_url(reply, pr_url)
        for reply in apply_reply_candidates(comment, replies, comments))


def comments_with_counting_outcome(comments, replies, pr_url=None):
    """The own-PR comments whose finding ends in a counting
    outcome, read from the latest reply whose trace names each
    one, else from the commit-URL rule."""
    return [comment for comment in comments
            if counts_by_outcome(comment, replies, pr_url, comments)]


def count_own_pr_comment_catches(comments, replies, runs, merged_at,
                                 pr_url=None):
    """count_comment_catches over the developer's own PR,
    where a comment counts only once its finding's outcome
    does."""
    return count_comment_catches(
        comments_with_counting_outcome(comments, replies, pr_url),
        runs, merged_at)


def count_comment_pages(pages, runs, merged_at):
    """Count a PR's catches across every page of its comments.

    pages holds one list of comments per page of GitHub's API
    results, in order; a page that still failed after its
    retries is None. Such a PR carries no comment count, so
    this returns None, never a count from the pages that
    loaded."""
    if any(page is None for page in pages):
        return None
    comments = [comment for page in pages for comment in page]
    counted = count_comment_catches(comments, runs, merged_at)
    if not runs:
        counted["no_review_run"] = review_session_catches.count_no_review_run(
            [comment for comment in comments
             if is_human_only_comment(comment)],
            runs, merged_at)
    return counted
