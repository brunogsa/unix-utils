---
name: watch-pr
description: "USE to watch one or more open PRs' CI until they settle, when the user says /watch-pr, 'watch this PR', or 'babysit CI'. Polls, fixes red checks, addresses review threads, decides when the watch stops and prints the CI outcome block."
---

# Watch PR

Watch a set of PRs until a stop rule ends the watch, then print the CI outcome block.

Polling, waiting, clones, fixing and review-thread handling are all documented, so a watch runs end to end from this file and its references.

## Usage

`/watch-pr [PR...] [--no-auto-solve] [--resume]`

- Name no PR to watch the current branch's PR, and its whole stack when it is one layer of a stack.

- `--no-auto-solve` starts the watch with auto-solve off, and a watch started without it has auto-solve on.
  - `address-pr-comments` and `implement` pass the auto-solve answer they hold.

- `--resume` re-enters a running watch, as `references/polling.md` describes.

## Start statement

- Make the first message of every watch say that closing the session ends the watch.
  - Why: the watch lives inside the session, so a user who closes it must know no poll runs afterward.

## Scripts

- `scripts/classify-checks.py` judges each PR's head checks.
  - `classify_pr` returns the PR's state: green, pending, red or "all skipped", plus its label and, for red, its reason.
  - `stop_rule_met` is true once no watched PR is pending.
  - `is_poll_due` says whether a poll may run: the last push and the end of the previous poll must each be at least 45 minutes old.

- `scripts/watch_state.py` stores each watch's state and holds the per-PR lock that keeps two watches off one PR.

## Polling, clones and call failures

- Read `references/polling.md` before the first poll and after every turn end or compaction.
  - It covers the wait between polls, `--resume`, the start-up sweep, judging by head check runs, the watch's clones, and what each call failure reports.

## Fix routing

- Read `references/fix-routing.md` when a poll finds a red check, before any fix.
  - It covers which branch a fix lands on, the cases that get no fix, how a fix propagates up a stack, and the reds a lower layer's failure causes.

## Pushes, conflicts and the test guard

- Read `references/push-and-conflicts.md` before the watch's first commit, push or merge, and at each poll start.
  - It covers the marker on every watch commit, a rejected push, conflict merges, merges left in progress, and the test guard.

## Review threads

- With auto-solve on, read `references/review-threads.md` at each poll start and after every compaction.
  - It covers which threads count as addressed, running `address-pr-comments` with `--auto` and the recursion flag, and what the watch state counts: its retries and each thread's reopens.

  - A standalone `/watch-pr` has auto-solve on by default.

- With auto-solve off, skip it, per "Stop rules".

## Fix rounds

A round is one fix attempt on one PR.

- Allow each PR 4 rounds, and a poll spends at most one round per PR, however many pushes it makes to that PR.
  - A fix attempt that errors, does not build or leaves nothing to commit still spends its round.

  - Propagation, a cherry-pick of a main fix, a merge from the remote, conflict resolution, a check re-run and a reply with no code spend no round.

- A PR that used its 4 rounds and is still red gets no 5th fix and is red "round cap hit".
  - Keep fixing the other PRs that have rounds left.

  - A red caused by the default branch still gets its cherry-pick, since a cherry-pick spends no round.

- End the watch at the 4-hour mark of its start, and push no fix whose push time plus `POLL_MIN_AGE` in `scripts/classify-checks.py` falls past that mark.
  - Why: no later poll could judge that push.

  - A poll that would start after the mark does not run, and the watch ends at the mark instead, as the last poll.

  - The last poll judges the stop rules first, and only then reports each PR still neither green nor settled red as red "window ended" and stops with stop reason "window ended".

  - A rate-limit pause that covers the mark makes no GitHub call, so every unsettled PR ends "window ended" and none is reported green from stale state.

- When a poll would otherwise stop the watch after the watch made fix commits, review them first with a fresh-context diff-only review, before the block prints.
  - This holds for every stop: all green, no PR left to fix, and the window end.

  - Review exactly the commits the watch made, conflict merges included, and stamp each finding with the SHA it reviewed.

  - Review only the commits made since the previous review, and repeat no earlier finding.
    - Report a finding outside those commits' diff only when it is Important.

  - A review that errors or returns nothing is never read as "no findings": it holds the watch for one more poll and runs again there.
    - After a second failure, or a failure at the last poll, the block's review result reads "not run (<error>)" with the unreviewed SHAs, and the watch may stop.

- An Important review finding on a PR with rounds left, while the window allows a push, is fixed in one of that PR's rounds.
  - Push it and resume polling.
  - The watch does not stop at that poll.

  - Report that PR green only once the checks on the pushed head commit passed, never on a head whose checks have not run.

- An Important review finding on a PR with no round left, or when the window allows no push, gets no fix.
  - List it open in the outcome block, with its SHA.

## Stop rules

Check them at the end of every poll, in this order.

- The watched set is empty: stop with stop reason "no PR left to watch".
  - A PR that merged, closed, was not found, or left the set on a failure no longer counts as watched.

  - One green PR plus one that left on an auth failure is not empty, and stops with "no PR left to fix", since the PR that left counts as settled red.

- `stop_rule_met` is true, every watched PR is green and no PR is settled red: stop at that poll.
  - "Green" here includes "no checks", "all checks skipped" and "flaky".

  - With auto-solve on, first run the diff-only review of the watch's own fix commits, per "Fix rounds", and stop only when it returns no Important finding.
    - Stop reason "all green", then print the outcome block.

    - Reply to no comment posted after the stop.

  - With auto-solve off, ignore review threads, never run address-pr-comments, and report each PR's open review threads in the block.
    - Stop reason "all green".

- `stop_rule_met` is true and at least one PR is settled red: stop at that poll with stop reason "no PR left to fix".

- The last poll was reached, per "Fix rounds", and neither rule above holds at it: stop with stop reason "window ended".

Never start another poll after a stop.

- On every stop, release the watch's locks with `release_watch` in `scripts/watch_state.py`, then print the outcome block.
  - Why: a lock lasts until its expiry (4 hours 45 minutes after the start), so an unreleased one keeps a later watch off the same PRs after this one ended.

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
