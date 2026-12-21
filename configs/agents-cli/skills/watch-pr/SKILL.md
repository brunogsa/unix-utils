---
name: watch-pr
description: "Watch PRs. Push base updates and CI fixes, and address trusted review threads by default. Use --no-auto-solve to skip review threads. Optionally follow a named GitHub Actions deploy after merge."
---

# Watch PR

Verify branch mergeability, complete trusted review threads, and fix
configured GitHub checks in that order. Print the CI outcome block when the
watch stops.

## Usage

`/watch-pr [PR...] [--no-auto-solve] [--deploy-workflow <workflow>] [--resume]`

- If you name no PR, watch the current branch's PR and its entire stack, if any.

- Auto-solve defaults to on. Pass `--no-auto-solve` to disable it.
  - `address-pr-comments` and `implement` pass their existing auto-solve choice.

- `--resume` re-enters a running watch, as `references/polling.md` describes.

- `--deploy-workflow` names the default branch's GitHub Actions deploy workflow. Supply one target PR or use the current branch's PR.

- For a watch without the flag or a deploy outside GitHub Actions, the user's “merged” or “deployed” message starts implement's after-deploy resume.

## Start statement

- Tell the user in the first message of every watch that closing the session ends the watch.
  - The session runs every poll. None can run after it closes.

## Scripts

- `scripts/classify-checks.py` judges mergeability, head checks and the combined watch result.
  - `classify_pr` returns the CI state, including separate outcomes for no
    checks, all checks skipped, or no successful checks.
  - `stop_rule_met` is true once no watched PR is pending.
  - `is_poll_due` requires at least 4 minutes since the later of the last push
    and the previous poll's end. A head without checks still gets 45 minutes
    for CI checks to appear.

- `scripts/watch_state.py` stores watch state for each PR.

## Polling, clones and call failures

- Read [polling](references/polling.md) before the first poll and after every
  turn end or compaction. Follow its poll order and final verification rules.

## Fix routing

- Read `references/fix-routing.md` when a poll finds a red check, before any fix.
  - It explains which branch needs the fix, when to skip a fix, how to propagate it up a stack and how to handle failures caused by a lower layer.

## Pushes, conflicts and the test guard

- Read `references/push-and-conflicts.md` before the watch's first commit, push or merge, and at each poll start.
  - It covers the marker on every watch commit, a rejected push, conflict merges, merges left in progress, and the test guard.

## Review threads

- With auto-solve on, read `references/review-threads.md` at each poll start and after every compaction.
  - It covers the completion result from `address-pr-comments --auto --in-watch`,
    retry limits, and the read-only recheck before stopping.

  - A standalone `/watch-pr` has auto-solve on by default.

- With auto-solve off, skip it, per "Stop rules".

## Fix rounds

A round is one fix attempt on one PR.

- Allow 4 rounds per PR. Each poll counts at most one round per PR, regardless of the number of pushes.
  - A failed attempt still counts, even if it fails to build or leaves nothing to commit.

  - Propagation, a cherry-pick of a main fix, a merge from the remote, conflict resolution, a check re-run and a reply with no code spend no round.

- If a PR is still red after 4 rounds, report it red "round cap hit". Never attempt a 5th fix.
  - Keep fixing the other PRs that have rounds left.

  - A red caused by the default branch still gets its cherry-pick, since a cherry-pick spends no round.

- End the watch after `WATCH_WINDOW` (4 hours) from its start. Push a fix only
  if its push time plus `POLL_MIN_AGE` falls within the window. Both durations
  come from `scripts/watch_timing.py`.
  - Why: no later poll could judge that push.

  - If the next poll would start after the deadline, skip it. Treat the deadline as the last poll.

  - At the last poll, apply the stop rules first. If none applies, mark each pending PR red "window ended" and stop with reason "window ended".

  - If a rate-limit pause spans the deadline, make no GitHub call. Report each unsettled PR as "window ended". Never use stale evidence to report green.

- Before stopping and printing the block, run a fresh-context, diff-only review if the watch made fix commits.
  - This applies to every stop, including all green, no PR left to fix and the window end.

  - Review exactly the commits the watch made, conflict merges included, and stamp each finding with the SHA it reviewed.

  - Review only the commits made since the previous review, and repeat no earlier finding.
    - Report a finding outside those commits' diff only when it is Important.

  - If the review errors or returns nothing, keep the watch open and retry at the next poll. An empty result does not mean "no findings".
    - After a second failure or any failure at the last poll, report "not run (<error>)" and the unreviewed SHAs in the block. The watch may then stop.

- Fix each Important review finding in one of that PR's rounds when it has rounds left and the window allows a push.
  - Push the fix and resume polling. Do not stop at that poll.

  - Report the PR green only after checks pass on the newly pushed head.

- Leave an Important review finding open if the PR has no rounds left or the window allows no push.
  - List it open in the outcome block, with its SHA.

## Stop rules

Check them at the end of every poll, in this order. The deploy flag adds the merge wait and handoff below.

- If the watched set is empty, stop with reason "no PR left to watch".
  - A PR that merged, closed, was not found, or left the set on a failure no longer counts as watched.

  - One green PR keeps the set nonempty. If the only other PR left on an auth failure, it counts as settled red. Stop with "no PR left to fix".

- `stop_rule_met` is true, every watched PR is green on fresh branch, thread,
  and CI evidence and no PR is settled red. Stop that poll.
  - A successful rerun can count as green. Report `no checks`,
    `all checks skipped` and `no successful checks` separately from green.

  - Apply the fix-commit review rules before the stop and complete the final
    verification in [poll order](references/polling.md#poll-order-and-final-verification).
    Stop reason `all green`.

  - With auto-solve off, report each PR's open review thread count. The
    fix-commit review still applies to branch and CI commits.

- If `stop_rule_met` is true and at least one PR is settled red, stop at that poll with reason "no PR left to fix".

- `stop_rule_met` is true, no PR is settled red, and at least one watched PR
  has no successful CI evidence. Stop with reason `CI pass not verified`.

- At the last poll defined in "Fix rounds", if no earlier rule applies, stop with reason "window ended".

Never start another poll after a stop. Print the outcome block when the watch stops.

## After-merge deploy watch

With `--deploy-workflow`, persist the workflow and target PR in watch state for `--resume`.

Keep the original four-hour deadline while waiting for the merge, finding the run and watching it.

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
- "review threads outstanding"
- "required check failed"
- "no checks on head"
- "conflict unresolved"
- "fix needs a test change"
- "round cap hit"
- "check timed out"
- "cancelled"
- "unattributed failure"
- "window ended"

Copy the classifier's `REASON_*` strings exactly for "no checks on head", "needs human action", "cancelled", "check timed out" and "unattributed failure".

Never report as red: "flaky", "no checks", "all checks skipped", "no successful checks", "merged", "closed", and "not found".

## CI outcome block

Fill in `assets/ci-outcome-block.md` and print it once when the watch stops.

- Show every watched PR with its URL and final state from the outcome block.
- Show every fix with its SHA, the check it fixed, its layer, where it propagated, and any fix PR opened and linked.
- List threads answered and awaiting human resolution, outstanding trusted
  threads, excluded threads, the stop reason and the fix-commit review result.
- Report poll-wait minutes and working minutes as two separate figures.
- Print no money or token figure.
