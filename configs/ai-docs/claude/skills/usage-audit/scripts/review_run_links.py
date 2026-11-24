"""Link local review runs to the PRs their branches opened."""


def was_open_at(pr, moment):
    is_closed_by_then = pr["closed_at"] is not None and pr["closed_at"] <= moment
    return pr["opened_at"] <= moment and not is_closed_by_then


def link_run(run, prs):
    """The PR a local review run belongs to, or None when it
    stays among the unlinked runs.

    A branch name can be reused, so only a PR from the run's
    repo whose head branch is exactly the run's branch counts.

    That PR is the one open when the run ended, else the first
    one opened after the run ended whose commits include the
    commit the run reviewed."""
    same_branch = [
        pr for pr in prs
        if pr["repo"] == run["repo"] and pr["head_branch"] == run["branch"]]
    for pr in same_branch:
        if was_open_at(pr, run["end"]):
            return pr
    opened_later = sorted(
        (pr for pr in same_branch
         if pr["opened_at"] > run["end"]
         and run["reviewed_commit"] in pr["commits"]),
        key=lambda pr: pr["opened_at"])
    return opened_later[0] if opened_later else None
