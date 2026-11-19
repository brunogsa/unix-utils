#!/usr/bin/env python3
# check-stack-merged-forward.py - check that every branch of
#   a stacked PR is merged into each open child PR branch.
#
# Usage:
#   check-stack-merged-forward.py <pr> [--repo owner/name]
#   check-stack-merged-forward.py <pr> --json
#   check-stack-merged-forward.py --help
#
# stdin: none. Run it inside a clone whose `origin` is the repo.
#
# stdout: per pair, "<parent> -> <child>: merged" or
#   "<parent> -> <child>: NOT merged (<n> commits)", walking
#   down at most 10 levels of child PRs; or
#   "<head>: no open child PRs" when the PR has none.
#
#   With --json, one object: "head", "pairs" (parent, child,
#   child_pr, merged, missing_commits) and "merge_order", the
#   pairs to merge top of the stack first.
#
#   Nothing when a gh or git call fails.
#
# exit: 0 every pair merged or no child PRs, 1 at least one pair
#   not merged, 2 a gh or git failure or a stack deeper than 10
import argparse
import json
import subprocess
import sys
from typing import NoReturn

MAX_STACK_DEPTH = 10

# `git merge-base --is-ancestor` exits 1 for "not an ancestor";
# any other non-zero code is an error, never a verdict.
NOT_AN_ANCESTOR = 1

MERGED = "merged"

MERGE_ORDER_KEYS = ("parent", "child", "child_pr", "missing_commits")


def fail(message) -> NoReturn:
    print(f"check-stack-merged-forward: {message}", file=sys.stderr)
    sys.exit(2)


def run(command):
    try:
        return subprocess.run(command, capture_output=True, text=True)
    except OSError as error:
        fail(f"cannot run {command[0]}: {error}")


def run_or_fail(command):
    result = run(command)
    if result.returncode != 0:
        fail(f"`{' '.join(command)}` exited {result.returncode}: {result.stderr.strip()}")
    return result.stdout


def read_gh_json(arguments, repo):
    repo_arguments = ["--repo", repo] if repo else []
    output = run_or_fail(["gh", *arguments, *repo_arguments])
    try:
        return json.loads(output)
    except json.JSONDecodeError as error:
        fail(f"`gh {' '.join(arguments)}` printed no JSON: {error}")


def get_head_branch(pr_number, repo):
    pr = read_gh_json(["pr", "view", str(pr_number), "--json", "headRefName"], repo)
    if not isinstance(pr, dict) or not isinstance(pr.get("headRefName"), str):
        fail(f"PR {pr_number} has no headRefName: {pr!r}")
    return pr["headRefName"]


def get_child_prs(head, repo):
    """[(number, headRefName)] of the open PRs based on head."""
    prs = read_gh_json(
        ["pr", "list", "--base", head, "--state", "open", "--json", "number,headRefName"],
        repo,
    )
    is_pr_list = isinstance(prs, list) and all(
        isinstance(pr, dict)
        and isinstance(pr.get("headRefName"), str)
        and isinstance(pr.get("number"), int)
        for pr in prs
    )
    if not is_pr_list:
        fail(f"open PRs based on {head} are not a list of number+headRefName objects: {prs!r}")
    return [(pr["number"], pr["headRefName"]) for pr in prs]


def get_merge_gap(parent, child):
    """(merged, missing): missing counts parent's non-merge
    commits child lacks, 0 when merged."""
    run_or_fail(["git", "fetch", "--quiet", "origin", parent, child])
    ancestry = run(["git", "merge-base", "--is-ancestor", f"origin/{parent}", f"origin/{child}"])
    if ancestry.returncode == 0:
        return True, 0
    if ancestry.returncode != NOT_AN_ANCESTOR:
        fail(f"cannot tell whether {parent} is in {child}: {ancestry.stderr.strip()}")
    missing = run_or_fail(
        ["git", "rev-list", "--count", "--no-merges", f"origin/{child}..origin/{parent}"]
    ).strip()
    if not missing.isdigit():
        fail(f"git rev-list printed no count for {child}..{parent}: {missing!r}")
    return False, int(missing)


def list_pairs(head, repo, depth):
    """One dict per parent -> child pair below head, each
    parent before its children."""
    child_prs = get_child_prs(head, repo)
    if child_prs and depth >= MAX_STACK_DEPTH:
        fail(f"stack is deeper than {MAX_STACK_DEPTH} levels below {head}; not checked")
    pairs = []
    for number, child in child_prs:
        merged, missing_commits = get_merge_gap(head, child)
        pairs.append({
            "parent": head,
            "child": child,
            "child_pr": number,
            "merged": merged,
            "missing_commits": missing_commits,
        })
        pairs += list_pairs(child, repo, depth + 1)
    return pairs


def get_merge_order(pairs):
    """Pairs to merge, parent before children: every unmerged
    pair, plus every pair below one, since the merge above
    moves its parent."""
    moving_branches = set()
    merge_order = []
    for pair in pairs:
        if pair["merged"] and pair["parent"] not in moving_branches:
            continue
        moving_branches.add(pair["child"])
        merge_order.append({key: pair[key] for key in MERGE_ORDER_KEYS})
    return merge_order


def print_text_report(head, pairs):
    if not pairs:
        print(f"{head}: no open child PRs")
    for pair in pairs:
        status = MERGED if pair["merged"] else f"NOT merged ({pair['missing_commits']} commits)"
        print(f"{pair['parent']} -> {pair['child']}: {status}")


def main():
    parser = argparse.ArgumentParser(
        description="Check that every branch of a stacked PR is merged into each "
        "open child PR branch below it. Reports only; never merges.",
    )
    parser.add_argument("pr_number", type=int, help="the PR at the top of the walk")
    parser.add_argument("--repo", help="owner/name, passed to gh as --repo")
    parser.add_argument(
        "--json",
        action="store_true",
        help='print {"head", "pairs", "merge_order"} instead of text; merge_order '
        "lists every pair to merge, top of the stack first",
    )
    arguments = parser.parse_args()

    head = get_head_branch(arguments.pr_number, arguments.repo)
    pairs = list_pairs(head, arguments.repo, depth=0)
    if arguments.json:
        print(json.dumps({"head": head, "pairs": pairs, "merge_order": get_merge_order(pairs)}))
    else:
        print_text_report(head, pairs)
    sys.exit(0 if all(pair["merged"] for pair in pairs) else 1)


if __name__ == "__main__":
    main()
