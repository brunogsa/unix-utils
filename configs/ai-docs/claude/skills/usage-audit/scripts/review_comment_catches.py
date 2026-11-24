"""Count a PR's human comments as escapes of its review runs."""

import review_session_catches


def is_escaping_comment(comment, runs, merged_at):
    return (review_session_catches.is_caught_after_review(
                comment, runs, merged_at)
            and not review_session_catches.is_undecided(comment)
            and review_session_catches.is_escape(comment))


def count_comment_catches(comments, runs, merged_at):
    """Escapes among a PR's human comments, with each one's URL.

    Each comment is a catch dict (see review_session_catches)
    plus its url. An agent judges the fields; this function
    only counts a comment posted after a run said done and
    before the merge. pointers lists the url of every escape,
    in comment order."""
    escaping = [
        comment for comment in comments
        if is_escaping_comment(comment, runs, merged_at)]
    return {
        "escapes": len(escaping),
        "pointers": [comment["url"] for comment in escaping],
    }
