"""review_transcript_runs.py - review runs in a transcript.

Usage:
  import importlib
  runs = importlib.import_module("review_transcript_runs")
  runs.runs_in_transcript(path=..., prs=..., repo_of_cwd=...)

stdin: none
stdout: none
exit: not a command; imported by capture-review-measures.py,
  which re-exports these names for the scripts and tests that
  reach them through it
"""

import functools
import importlib
import re
from pathlib import Path

review_run_links = importlib.import_module("review_run_links")
review_runs = importlib.import_module("review_runs")
review_run_yield = importlib.import_module("review_run_yield")
review_verdict_counts = importlib.import_module("review_verdict_counts")
usage_report_core = importlib.import_module("usage_report_core")
parse_ts = usage_report_core.parse_ts

REVIEW_SKILLS = review_runs.learning_store().REVIEW_SKILLS
PR_REVIEW_SKILL = "pr-review"
QUALITY_GATE_SKILL = "quality-gate"
SUBAGENTS_FOLDER_NAME = "subagents"
PR_URL_PATTERN = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/pull/\d+")


def record_texts(record):
    content = (record.get("message") or {}).get("content")
    return list(usage_report_core.iter_text_payloads(content))


def invocation_of(path, skill, start):
    """The transcript record that invokes skill at start, the
    start review_runs.find_runs gives a run; None when no
    record does."""
    for record in usage_report_core.iter_records(path):
        if (parse_ts(record.get("timestamp")) == start
                and any(f"/{skill}" in text for text in record_texts(record))):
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


def pr_url_on_branch(*, repo, branch, run_end, prs, link_rule):
    """The URL of the PR link_rule picks for the repo's branch
    at run_end, or None. No reviewed commit is passed, so the
    by-commit link rule never matches here."""
    linked = link_rule(
        {"repo": repo, "branch": branch, "end": run_end,
         "reviewed_commit": None, "commits": []},
        [{**pr, "commits": []} for pr in prs])
    return None if linked is None else linked["url"]


def link_rule_for(skill):
    """The review_run_links rule that links a run of skill to a
    PR: a quality-gate run also links to the PR opened after it
    ended."""
    if skill == QUALITY_GATE_SKILL:
        return review_run_links.link_run_before_open
    return review_run_links.link_run


def linked_pr_url(*, skill, invocation, run_end, prs, repo_of_cwd):
    """The URL of the PR a review run belongs to, or None.

    A pr-review run links by the PR URL passed to it. Any other
    run links by branch, qualified by the repo of the folder it
    ran in, to the PR open on that branch at the run's end.
    A quality-gate run also links to the PR opened after it
    ended."""
    if skill == PR_REVIEW_SKILL:
        passed_urls = [match.group(0) for text in record_texts(invocation)
                       if (match := PR_URL_PATTERN.search(text))]
        if passed_urls:
            return passed_urls[0]
    repo, branch = repo_and_branch_of(invocation, repo_of_cwd)
    if not branch or repo is None:
        return None
    return pr_url_on_branch(
        repo=repo, branch=branch, run_end=run_end, prs=prs,
        link_rule=link_rule_for(skill))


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


def verdict_path_named_in(path, cwd, skill=QUALITY_GATE_SKILL):
    """The last verdict path of the skill the transcript prints,
    made absolute against cwd; None when it prints none."""
    markdown_path = re.compile(r"[^\s`'\"()<>]+\.md")
    report_prefix = f"review_{skill}_"
    named = None
    for record in usage_report_core.iter_records(path):
        for text in record_texts(record):
            for match in markdown_path.finditer(text):
                candidate = Path(match.group(0))
                if candidate.name.startswith(report_prefix):
                    named = candidate
    if named is None:
        return None
    return Path(cwd or ".") / named


def extra_run_yield_of(*, path, verdict_path):
    """The extra-run yield of the quality-gate run in the
    transcript, as the dict a run saves; verdict_path is the
    verdict file the transcript names, or None. left_out says
    why a run that cannot count does not."""
    if verdict_path is None:
        return review_run_yield.left_out_review(
            path, "the transcript names no verdict file")._asdict()
    return review_run_yield.read_verdict_file(verdict_path)._asdict()


def verdict_values_of(*, path, cwd, skill):
    """The run values the skill's verdict file gives: the
    quality-gate run's extra-run yield, and the finding counts
    and drops of any skill whose verdict file has a Dropped
    section. Empty when there is nothing to read."""
    values = {}
    verdict_path = verdict_path_named_in(path, cwd, skill)
    if skill == QUALITY_GATE_SKILL:
        values["extra_run_yield"] = extra_run_yield_of(
            path=path, verdict_path=verdict_path)
    if verdict_path is not None:
        values.update(
            review_verdict_counts.read_verdict_counts(verdict_path) or {})
    return values


def run_from(*, path, skill, found, prs, repo_of_cwd):
    """The dict one found run saves as, linked to its PR or
    carrying the repo and branch of its own invocation; None
    when no PR could ever claim it."""
    run_end = found.end if found.end is not None else last_record_time(path)
    invocation = invocation_of(path, skill, found.start)
    if run_end is None or invocation is None:
        return None
    run = {
        "pr_url": linked_pr_url(
            skill=skill, invocation=invocation, run_end=run_end,
            prs=prs, repo_of_cwd=repo_of_cwd),
        "transcript": str(path), "skill": skill,
        "start": found.start, "end": run_end}
    run.update(verdict_values_of(
        path=path, cwd=invocation.get("cwd"), skill=skill))
    repo, branch = repo_and_branch_of(invocation, repo_of_cwd)
    if run["pr_url"] is not None:
        return run
    if repo is not None and branch:
        return {**run, "repo": repo, "branch": branch}
    return None


def found_runs_of(path):
    """Each review run the transcript holds, as (skill, Run)."""
    invoked = skills_invoked(path)
    return [(skill, found)
            for skill in REVIEW_SKILLS if skill in invoked
            for found in review_runs.find_runs(path, skill)]


@functools.lru_cache(maxsize=8)
def _found_runs_of_cached(path, modified_ns):
    """found_runs_of(path) kept per transcript, so the inner-leg
    check of each subagent transcript parses its session's main
    transcript once; modified_ns only keys the cache, so an
    edited transcript is parsed again."""
    return tuple(found_runs_of(path))


def found_runs_of_main_transcript(path):
    """The review runs of the session's main transcript when
    path is one of its subagent transcripts
    (<session>/subagents/agent-<id>.jsonl); none otherwise."""
    path = Path(path)
    if path.parent.name != SUBAGENTS_FOLDER_NAME:
        return []
    session_folder = path.parent.parent
    main_transcript = session_folder.parent / f"{session_folder.name}.jsonl"
    if not main_transcript.exists():
        return []
    return list(_found_runs_of_cached(
        main_transcript, main_transcript.stat().st_mtime_ns))


def is_inner_leg(found, open_candidates):
    """True when another review run was still open at the
    moment this one started: it started earlier and has not
    ended, or ends later."""
    return found.start is not None and any(
        other.start is not None and other.start < found.start
        and (other.end is None or found.start < other.end)
        for other in open_candidates)


def runs_in_transcript(*, path, prs, repo_of_cwd):
    """The review runs the transcript holds, as the dicts
    review_runs.capture_run_values saves.

    A run no PR claims yet has pr_url None and carries its repo
    and branch, so a later capture can link it once its PR is
    found. A run with no known repo or branch is left out: no
    PR could ever claim it.

    A run that starts while another review run is open carries
    inner_leg True; a direct run carries no such key."""
    runs = []
    found_runs = found_runs_of(path)
    open_candidates = [found for _, found in found_runs]
    open_candidates += [
        found for _, found in found_runs_of_main_transcript(path)]
    for skill, found in found_runs:
        run = run_from(
            path=path, skill=skill, found=found, prs=prs,
            repo_of_cwd=repo_of_cwd)
        if run is None:
            continue
        if is_inner_leg(found, open_candidates):
            run["inner_leg"] = True
        runs.append(run)
    return runs
