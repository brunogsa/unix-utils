---
name: watch-pr
description: "USE to watch one or more open PRs' CI until they settle, when the user says /watch-pr, 'watch this PR', or 'babysit CI'. Decides when the watch stops and prints the CI outcome block. Polling, fixing and thread handling are not documented here yet."
---

# Watch PR

Watch a set of PRs until a stop rule ends the watch, then print the CI outcome block.

This file covers only the start statement, the stop rules and the outcome block. Polling, waiting, clones and review-thread handling are not written yet, so a watch cannot run end to end from this file alone.

## Start statement

- Make the first message of every watch say that closing the session ends the watch.
  - Why: the watch lives inside the session, so a user who closes it must know no poll runs afterward.

## Scripts

- `scripts/classify-checks.py` judges each PR's head checks.
  - `classify_pr` returns the PR's state: green, pending or red, plus its label and, for red, its reason.
  - `stop_rule_met` is true once no watched PR is pending.
  - `is_poll_due` says whether a poll may run: the last push and the end of the previous poll must each be at least 45 minutes old.

- `scripts/watch_state.py` stores each watch's state and holds the per-PR lock that keeps two watches off one PR.

## Polling, clones and call failures

- Read `references/polling.md` before the first poll and after every turn end or compaction.
  - It covers the wait between polls, `--resume`, the start-up sweep, judging by head check runs, the watch's clones, and what each call failure reports.

## Fix routing

- Read `references/fix-routing.md` when a poll finds a red check, before any fix.
  - It covers which branch a fix lands on, the cases that get no fix, how a fix propagates up a stack, and the reds a lower layer's failure causes.

## Stop rules

Check them at the end of every poll, in this order.

- The watched set is empty: stop with stop reason "no PR left to watch".
  - A PR that merged, closed, was not found, or left the set on a failure no longer counts as watched.

  - One green PR plus one that left on an auth failure is not empty, and stops under the last rule below.

- `stop_rule_met` is true and every watched PR is green: stop at that poll.
  - "Green" here includes "no checks", "all checks skipped" and "flaky".

  - With auto-solve on, first run the diff-only review of the watch's own fix commits, and stop only when it returns no Important finding.
    - Stop reason "all green", then print the outcome block.

    - Reply to no comment posted after the stop.

  - With auto-solve off, ignore review threads, never run address-pr-comments, and report each PR's open review threads in the block.
    - Stop reason "all green".

- `stop_rule_met` is true and at least one PR is settled red: stop at that poll with stop reason "no PR left to fix".

Never start another poll after a stop.

## Red reasons

Report every red PR with exactly one reason from this closed list, in precedence order, spelled exactly as written.

- "auth failure"
- "infra failure: <error>"
- "branch rewritten"
- "conflicts with base"
- "lower layer closed: <layer>"
- "lower layer red: <layer> <reason>", where "not watched" is a valid reason
- "main red"
- "needs human action"
- "no checks on head"
- "conflict unresolved"
- "fix needs a test change"
- "round cap hit"
- "check timed out"
- "cancelled"
- "unattributed failure"
- "window ended"

The classifier spells "no checks on head", "needs human action", "cancelled", "check timed out" and "unattributed failure" as its `REASON_*` constants; copy those strings, never reword them.

Never report as red: "flaky", "no checks", "all checks skipped", "merged", "closed", "not found" and "already watched".

## CI outcome block

Print the block from `assets/ci-outcome-block.md`, filled in, once, when the watch stops.

- Show every watched PR with its URL and one final state: green, "all checks skipped", red with its reason, or merged or closed.
- Show every fix with its SHA, the check it fixed, its layer, where it propagated, and any fix PR opened and linked.
- List the threads addressed, the stop reason and the fix-commit review result.
- Report poll-wait minutes and working minutes as two separate figures.
- Print no money or token figure.
