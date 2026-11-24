"""Count a PR's human comments as escapes of its review runs."""

import unicodedata

import review_run_links
import review_session_catches


AI_AUTHOR_KIND = "ai"
BOT_AUTHOR_KIND = "bot"
NON_HUMAN_AUTHOR_KINDS = (AI_AUTHOR_KIND, BOT_AUTHOR_KIND)
INVALID_OUTCOME = "INVALID"
PR_REVIEW_FOOTER = "gerado por IA, revisado pelo usuário"
ADDRESS_SKILL_SIGNATURE = "_via Claude Code (`address-pr-comments"
AI_MARKS = (PR_REVIEW_FOOTER, ADDRESS_SKILL_SIGNATURE)


def carries_ai_mark(comment):
    """True when the comment's body holds a mark an AI skill
    appends, whoever posted it.

    The signature is matched up to its skill name, so the plain
    form and the --auto-solve form both match. The body is
    NFC-normalized first, so a footer whose accented letter
    arrives decomposed still matches."""
    body = unicodedata.normalize("NFC", comment.get("body", ""))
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


def is_escaping_comment(comment, runs, merged_at):
    return (is_human_comment(comment)
            and not comment.get("matches_ai_finding", False)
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
    in no rate; the next call, once a PR opens, links it.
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
