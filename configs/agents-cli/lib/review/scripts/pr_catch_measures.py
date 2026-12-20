"""The per-PR measures that exist only at PR level: style
suggestions, and bugs found in code no review run read."""

import review_comment_catches
import review_session_catches


def pr_catch_measures(*, pages, runs, merged_at):
    """The PR's style suggestions and unreviewed-code bugs, each
    counted by review_session_catches over the PR's human-only
    comments, one comment at a time so a comment added to a
    pending review is judged against its run's own end."""
    comments = [
        comment for page in pages for comment in page
        if review_comment_catches.is_human_only_comment(comment)]
    style_suggestions = 0
    unreviewed_code_bugs = 0
    for comment in comments:
        judged_runs = review_comment_catches.runs_judging(comment, runs)
        style_suggestions += review_session_catches.count_catches(
            [comment], judged_runs, merged_at)["style_suggestions"]
        unreviewed_code_bugs += review_session_catches.count_unreviewed_code_bugs(
            [comment], judged_runs, merged_at)
    return {
        "style_suggestions": style_suggestions,
        "unreviewed_code_bugs": unreviewed_code_bugs,
    }
