"""Link local review runs to the PRs their branches opened."""


def was_open_at(pr, moment):
    is_closed_by_then = pr["closed_at"] is not None and pr["closed_at"] <= moment
    return pr["opened_at"] <= moment and not is_closed_by_then


def link_run(run, prs):
    """The PR a local review run belongs to, or None when it
    stays among the unlinked runs.

    A branch name can be reused, so only a PR from the run's
    repo whose head branch is exactly the run's branch counts.

    That PR is the one open when the run ended."""
    same_branch = [
        pr for pr in prs
        if pr["repo"] == run["repo"] and pr["head_branch"] == run["branch"]]
    for pr in same_branch:
        if was_open_at(pr, run["end"]):
            return pr
    return None


def link_run_before_open(run, prs):
    """The PR a quality-gate run belongs to when the run ended
    before its branch's PR opened, or None when it stays among
    the unlinked runs.

    Only PRs from the run's repo whose head branch is exactly
    the run's branch count. A PR already open when the run
    ended links the way link_run links it.

    Otherwise that is the first PR opened after the run ended.
    A PR that had closed by the run's end never counts."""
    candidates = [
        pr for pr in prs
        if pr["repo"] == run["repo"] and pr["head_branch"] == run["branch"]
        and (pr["closed_at"] is None or pr["closed_at"] > run["end"])]
    if not candidates:
        return None
    return min(candidates, key=lambda pr: pr["opened_at"])
