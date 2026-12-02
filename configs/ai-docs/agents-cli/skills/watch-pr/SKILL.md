---
name: watch-pr
description: "Watch PR checks, fix failures and address eligible review threads in auto-solve mode (default for a standalone watch). Use --no-auto-solve for monitoring. Optionally follow a named GitHub Actions deploy workflow after merge."
---

# Watch PR

Watch a set of PRs until a stop rule ends the watch, then print the CI outcome block.

Polling, waiting, clones, fixing and review-thread handling are all documented, so a watch runs end to end from this file and its references.

## Usage

`/watch-pr [PR...] [--no-auto-solve] [--deploy-workflow <workflow>] [--resume]`

- Name no PR to watch the current branch's PR, and its whole stack when it is one layer of a stack.

- `--no-auto-solve` starts the watch with auto-solve off, and a watch started without it has auto-solve on.
  - `address-pr-comments` and `implement` pass the auto-solve answer they hold.

- `--resume` re-enters a running watch, as `references/polling.md` describes.

- `--deploy-workflow` names the default branch's GitHub Actions deploy workflow. Supply one target PR or use the current branch's PR.

- For a watch without the flag or a deploy outside GitHub Actions, the user's “merged” or “deployed” message starts implement's after-deploy resume.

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

Check them at the end of every poll, in this order. The deploy flag adds the merge wait and handoff below.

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

## After-merge deploy watch

With `--deploy-workflow`, persist the workflow and target PR in watch state for `--resume`.

Use the original four-hour deadline for the merge wait, run discovery and run watch.

1. Check the target PR's merge status before applying the stop rules on every poll. If it merged, go to step 2 even if it has left the watched set.

   - At the all-green stop with the target still open, wait for its merge using the usual poll schedule.

   - If the target closes without merging or the window ends before merge, stop and report that the merge was never observed.

2. When the target merges, leave PR-head polling and inspect the merge in the base repository.

   ```sh
   gh pr view "$pr" --repo "$repo" --json state,mergeCommit,baseRefName
   gh repo view "$repo" --json defaultBranchRef --jq '.defaultBranchRef.name'
   ```

   - For a `MERGED` PR targeting the default branch, use `mergeCommit.oid` as `sha` and `baseRefName` as `branch`.

   - If the PR merged into another branch, stop the deploy watch and report its base. The manual fallback applies to the eventual default-branch deploy.

   ```sh
   gh run list --repo "$repo" --workflow "$workflow" --branch "$branch" --commit "$sha" \
     --json databaseId,headBranch,headSha,status,conclusion,url
   ```

   - If the merge SHA or a matching run is missing, retry within the window. If multiple runs match, ask which run ID belongs to this deploy.

   - Confirm the run's exact `headSha` and `headBranch` before passing its `databaseId` to the watch.

3. Check the merge commit's CI with `gh run list --commit "$sha" --branch "$branch" --repo "$repo"` and inspect its CI runs with `gh run view`.

   - On red CI, report the failing run link and go to the decision below.

4. Run `gh run watch "$run_id" --repo "$repo" --exit-status` using Python's `subprocess.run` timeout for the remaining window.

   - Read back the same run's status and conclusion with `gh run view`. Recheck merge CI before the success handoff.

   - On completed `success` with no red merge CI, pass the PR, SHA and verified run links to [implement's after-deploy resume](../implement/SKILL.md).

   - A completed deploy with any other conclusion failed. Report an unconfirmed result at the deadline as unfinished, with any lookup or watch error.

5. On a failed or unfinished deploy, write the resume reference's `NOT PROVEN` line in the delivery report. Include the run link or merge SHA.

   - For red CI, a failed deploy or an unfinished deploy, keep the checks open. Present a hotfix or revert proposal and wait for the user's decision.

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
