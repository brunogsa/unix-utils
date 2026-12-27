---
name: watch-pr
description: "Watch PRs. Push base updates and CI fixes, and address trusted review threads by default. Use --no-auto-solve to skip review threads. Optionally follow a named GitHub Actions deploy after merge."
---

# Watch PR

First verify that the branch can merge. Then address trusted review threads and fix the configured GitHub checks, in that order. Print the CI outcome block when the watch stops.

## Usage

`/watch-pr [PR...] [--no-auto-solve] [--deploy-workflow <workflow>] [--resume]`

- If you name no PR, watch the current branch's PR and its entire stack, if any.

- Auto-solve defaults to on. Pass `--no-auto-solve` to disable it.
  - `address-pr-comments` and `implement` pass their existing auto-solve choice.

- `--resume` re-enters a running watch, as [resuming a watch](#resuming-a-watch) describes.

- `--deploy-workflow` names the default branch's GitHub Actions deploy workflow. Supply one target PR or use the current branch's PR.

- If you omit the flag or deploy outside GitHub Actions, resume implement's after-deploy steps when the user says “merged” or “deployed”.

## Start statement

- Tell the user in the first message of every watch that closing the session ends the watch.
  - The session runs every poll. None can run after it closes.

## Scripts

- [The check classifier](scripts/classify-checks.py) judges mergeability, head checks and the combined watch result.
  - `classify_pr` reports the CI state. It distinguishes no checks, all checks skipped and no successful checks.
  - `stop_rule_met` is true once no watched PR is pending.
  - `is_poll_due` requires at least 4 minutes after the last push or the end of the last poll, whichever came later.

    If the head has no checks, still allow 45 minutes for them to appear.

- [The state module](scripts/watch_state.py) stores watch state for each PR. Follow [saving review progress](references/review-threads.md#saving-review-progress) for every write.

The [timing helper](scripts/watch_timing.py) sets the polling intervals. See the [watch tests](scripts/tests/) for expected behavior.

## Polling, clones and call failures

Read this before the first poll, after each turn ends and after each compaction.

### Waiting between polls

- Save watch state before waiting, including the last push, previous poll end, and any rate-limit pause.

- Use `is_poll_due` in `scripts/classify-checks.py` to check both timestamps against `POLL_MIN_AGE` (4 minutes).

- Before each poll, check the due time, any rate-limit reset, and the original four-hour deadline.

  - If no poll can run by the deadline, wait only until the deadline and apply the stop rules.

  - Make no GitHub calls if you wake after the deadline.

- In Codex, keep the turn active and wait silently with `clock.sleep` or foreground shell `sleep`.

  - Wait at most 60 seconds per call and recheck the clock after each wakeup.

  - Run the next poll as soon as it is due and calls are allowed.

- In Claude Code, round the next allowed poll time up to the next whole minute in local time for cron.

  - When that minute is before the deadline, schedule the exact prompt `/watch-pr --resume` as a one-shot `CronCreate`.

  - On confirmed scheduling, end the turn with exactly `(_')> Next watch-pr poll scheduled.` so the Stop hook skips the alert.

  - If you cannot schedule the poll or it would start at or after the deadline, wait in the current turn as Codex does.

  - If a scheduled resume wakes early, finish the wait in that turn before calling GitHub.

- Closing the session ends the watch.

### Resuming a watch

After a wakeup or compaction, `--resume` restores state with `read_state` in `scripts/watch_state.py` before rechecking the due time.

### Starting a watch

- Run `configs/agents-cli/scripts/prune-runtime.py` on `skills/watch-pr/watch-state/` and `skills/watch-pr/clones/`, then sweep the watch's own clones.
  - Old state and clone files accumulate past the retention period. A stale clone can still contain an old branch.

- Validate requested PRs with `start_watch` in `scripts/watch_state.py` before creating their state. The `pr_exists` lookup returns `False` only when GitHub confirms the PR is missing.

- Build the new watch's state with `start_new_watch` in `scripts/watch_state.py`, passing the earlier watch's state when one exists.
  - It resets watch limits, reviewed SHAs and start time. Preserve review progress, open fix PRs, propagation and assigned reasons.

- When `/watch-pr` runs standalone on one layer of a stack, watch every layer of that stack.

- Remove a merged or closed PR from the watched set immediately and report its state and URL in the outcome block.

### Merges left in progress

- At the start of every poll, abort any merge or cherry-pick left in progress in each of the watch's clones, with `git merge --abort` or `git cherry-pick --abort`.
  - A turn ending, compaction or a crash can interrupt conflict resolution. The next poll needs a clean clone.

- If a teammate force-pushes while the watch has no pending local commit, move the anchor to origin's new head at the next poll. Do not count this as a rewrite.

### Poll order and final verification

- For each open PR, verify [branch mergeability](#verify-and-update-the-pr-branch), complete [review threads](references/review-threads.md) when enabled, then evaluate configured GitHub checks. Wait until each step is ready before starting the next.

- Work from the lowest watched stack layer upward. Every push invalidates earlier results for that PR.

- Give `classify_watch_result` the branch result, thread completion status (`opted out` when disabled) and CI results for the current head.

- Keep the poll pending while branch or thread work remains, even with green CI. Pass final branch or call failures to the stop rules with their own reasons.

- After reviewing fix commits and immediately before declaring success, recheck the configured checks on the head and the status of required checks.

- Have `address-pr-comments` recheck enabled threads after CI, then re-read the live PR head, base, and mergeability.

- Require the same head and base throughout the final checks. If either SHA changes, repeat branch verification.

- If the thread snapshot changed, repeat `address-pr-comments`, then recheck CI and the final snapshot.

- Use the normal schedule and deadline if work carries over.

### Judging a poll's checks

- Judge each PR with `classify_pr` in `scripts/classify-checks.py` using configured check runs and commit statuses on the current head. Fix actionable failures.
  - Pass the PR's `rerun_keys`, `known_cause_keys` and `earlier_heads_had_checks` as `history`.
  - Rerun the check for each key in `rerun` and add the key to `rerun_keys`. For a red result with `fix: true`, follow [CI fix routing](references/fix-routing.md).

  - Save the state with `write_state` before waiting or ending the turn.
  - Both key lists persist across heads unless the caller clears them. The key is `(app id, workflow path, check name)`.

- GitHub's REST check-run items omit `workflow_path` and `pushed_at`. Add both before calling `classify_pr` to avoid a `KeyError`.
  - Set each check run's `workflow_path` to the `path` of the workflow run (`GET /repos/{owner}/{repo}/actions/runs?head_sha=<sha>`) whose `check_suite_id` matches the check run's `check_suite.id`.

  - Use an empty string for `workflow_path` if no workflow produced the check, as with a third-party app.

  - Set the head's `pushed_at` to the time the watch pushed the commit. If the watch didn't push it, use the first time the watch recorded that SHA.
    - The commit date may precede the push, making a new head look old enough to count as "no checks".

- Read `gh pr checks <pr> --repo <base-repo> --required --json name,state,bucket,link` for required check status. Keep expected or running checks pending.

- When a failed required check blocks a green head, inspect its current run. Before reproducing a test-merge failure, verify its commit corresponds to the pinned head and base.

- Send actionable failures to [CI fix routing](references/fix-routing.md). Otherwise, report `required check failed` with the check name and URL.

- Require passing evidence on the head even if the required list is empty or returns 404. See [GitHub required check troubleshooting](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks).

### Clones and the developer's working tree

Do every fetch, fix, merge, commit and push in the watch's own clone under `skills/watch-pr/clones/` to preserve the developer's branch and uncommitted edits.

### Call failures

If a call fails, follow [the retry rules](references/poll-call-failures.md) before retrying or assigning the PR its final status.

### Verify and update the PR branch

Treat the watched repo as the base. Before threads or CI, read `headRepository`, `headRepositoryOwner`, `headRefName`, `headRefOid`, `baseRefName`, `baseRefOid`, `state`, `mergeable` and `mergeStateStatus` with `gh pr view --repo <base-repo> --json`.

Start each stack at the lowest watched layer. After a push to a lower layer, fetch its current head before inspecting a child.

Finish work on the lowest unmerged layer before starting the next. Move on when only human action remains.

Use `classify_mergeability` in `scripts/classify-checks.py`. Treat an unknown result as pending. GitHub's `BEHIND` requires a base update. Either `CONFLICTING` or `DIRTY` means there is a conflict.

Read [merge state definitions](https://docs.github.com/en/graphql/reference/pulls) and [branch-update rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

Even when branches can merge, draft status, missing approvals or unresolved conversations may block the PR. Report confirmed actions for humans separately from branch mergeability.

### Updating the branch

1. In the watch clone, fetch the exact PR head and base from their respective repositories. Verify their SHAs against the live PR before merging.

   If the live base is already an ancestor locally but GitHub still requires an update, wait for GitHub to refresh the merge status.

2. Merge the pinned base into the checked-out PR head without rewriting history. Resolve conflicts and verify the resolution with focused checks.

   Apply the [test guard](references/push-and-conflicts.md#the-test-guard) to changes the watch made. Confirm that both pinned SHAs are ancestors of the result.

   Abort if you cannot resolve or verify the merge safely. Report `conflicts with base` for an unresolved initial base conflict. Follow the [call-failure rules](references/poll-call-failures.md) for other failures.

3. Before pushing, check that the live head and base still match. If either changed, discard the unpublished attempt and repeat the checks with the new refs.

   Mark the merge commit as a watch commit. Use the guarded plain [push](references/push-and-conflicts.md) to the PR’s original head repository and ref. Read back the published head.

   Record the merge for the final review of fix commits. This update uses no fix round and has the same deadline as other watch pushes.

After a push, discard all earlier thread and check results for that PR. Confirm the branch is mergeable on the new head before proceeding.

## Fix routing

- Read [CI fix routing](references/fix-routing.md) when a poll finds a failing check, before attempting any fix.
  - It explains which branch needs the fix, when to skip a fix, how to propagate it up a stack and how to handle failures caused by a lower layer.

## Pushes, conflicts and the test guard

- Read [push and conflict handling](references/push-and-conflicts.md) before the first fix, commit, push or merge. After compaction, reread it before the next such action.
  - It covers the marker on every watch commit, a rejected push, conflict merges and the test guard.

## Review threads

- With auto-solve on, read [review thread handling](references/review-threads.md) at each poll start and after every compaction.
  - Require a fresh [claim for each reply](references/review-threads.md#tracking-replies) before `address-pr-comments --auto --in-watch` sends or retries. Keep the final completion check read-only.

  - A standalone `/watch-pr` has auto-solve on by default.

- Without auto-solve, skip threads. Save commit reviews.

## Fix rounds

A round is one fix attempt on one PR.

- Allow 4 rounds per PR. Each poll counts at most one round per PR, regardless of the number of pushes.
  - A failed attempt still counts, even if it fails to build or leaves nothing to commit.

  - Carrying a fix up the stack, cherry-picking a main fix, merging from the remote, resolving conflicts, rerunning checks and replying without code use no rounds.

- If a PR is still red after 4 rounds, report it red "round cap hit". Never attempt a 5th fix.
  - Keep fixing the other PRs that have rounds left.

  - Still cherry-pick fixes for default branch failures because these cherry-picks use no rounds.

- End the watch `WATCH_WINDOW` (4 hours) after it starts. Push a fix only if the push time plus `POLL_MIN_AGE` falls within the window.

  Both durations come from `scripts/watch_timing.py`. A later push would leave no time for a poll to check it.

  - If the next poll would start after the deadline, skip it. Treat the deadline as the last poll.

  - At the last poll, apply the stop rules first. If none applies, mark each pending PR red "window ended" and stop with reason "window ended".

  - If a rate-limit pause spans the deadline, make no GitHub call. Report each unsettled PR as "window ended". Never use stale evidence to report green.

- If the watch made commits, review its fixes and conflict merges before every stop with a fresh read-only reviewer under [shared dispatch](../dispatch-and-verify-agents/SKILL.md) and [reviewer standards](../reviewer-standards/SKILL.md).
  - Pin watch commits and stamp findings by SHA. Check new diffs, earlier IDs, repairs and affected callers. Report outside findings only when Important.

  - Persist [review history](references/review-threads.md#saving-review-progress) even without auto-solve. Polls and restarts preserve pending work.
    - Retry missing responses next poll. After two errors or one at the last poll, report "not run (<error>)" and unreviewed SHAs.

- On `fail` with `can_review`, batch only authorized, confirmed Important blockers marked `repair` when another assessment and permitted push fit. Observe the PR's fix rounds. Push and resume polling.
  - Require focused follow-up approval and fresh green checks on the pushed head before success. Report every unresolved ID and SHA at cutoff.

- Incomplete or [held reviews](references/review-threads.md#starting-another-assignment) prevent green even after a restart. Report open IDs and SHAs before applying the stop rules.

  At exhaustion, stop repairs for that assignment. Continue independent PRs and eligible reply-only comments within the existing limits.

## Stop rules

Check these rules in order at the end of every poll. With the deploy flag, also follow the merge and deployment steps below.

- If the watched set is empty, stop with reason "no PR left to watch".
  - A PR that merged, closed, was not found, or left the set on a failure no longer counts as watched.

  - One green PR keeps the set nonempty. If the only other PR left because authentication failed, count it as settled red. Stop with "no PR left to fix".

- Stop this poll if `stop_rule_met` is true, fresh branch, thread and CI evidence shows every watched PR is green, and no PR is settled red.
  - A successful rerun can count as green. Report `no checks`, `all checks skipped` and `no successful checks` separately from green.

  - Before stopping, review fix commits as required and complete the final verification in [poll order](#poll-order-and-final-verification). Use stop reason `all green`.

  - With auto-solve off, report each PR's open review thread count. Still review fix commits for branch updates and CI.

- If `stop_rule_met` is true and at least one PR is settled red, stop at that poll with reason "no PR left to fix".

- If `stop_rule_met` is true, no PR is settled red and at least one watched PR lacks evidence of successful CI, stop with reason `CI pass not verified`.

- At the last poll defined in "Fix rounds", if no earlier rule applies, stop with reason "window ended".

Never start another poll after a stop. Print the outcome block when the watch stops.

## After-merge deploy watch

With `--deploy-workflow`, save the workflow and target PR in watch state so `--resume` can use them.

Keep the original four-hour deadline while waiting for the merge, finding the run and watching it.

1. Check the target PR's merge status before applying the stop rules on every poll. If it merged, go to step 2 even if it has left the watched set.

   - At the all-green stop with the target still open, wait for its merge using the usual poll schedule.

   - If the target closes without merging or the window ends before merge, stop and report that the merge was never observed.

2. When the target merges, stop polling the PR head and inspect the merge in the base repository.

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

   - If CI fails, report the failing run link and go to the decision below.

4. Run `gh run watch "$run_id" --repo "$repo" --exit-status` using Python's `subprocess.run` timeout for the remaining window.

   - Read the same run's status and conclusion with `gh run view`. Recheck merge CI before reporting success to implement.

   - On completed `success` with no red merge CI, pass the PR, SHA and verified run links to [implement's after-deploy resume](../implement/SKILL.md).

   - A completed deploy with any other conclusion failed. Report an unconfirmed result at the deadline as unfinished, with any lookup or watch error.

5. On a failed or unfinished deploy, add the [deployment failure line](../../formats/delivery-report.md#open-items) to the delivery report.

   - For red CI, a failed deploy or an unfinished deploy, keep the checks open. Present a hotfix or revert proposal and wait for the user's decision.

## Red reasons

For each red PR, use the first applicable reason from this list. Copy it exactly and give only one reason.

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

Never classify "flaky", "no checks", "all checks skipped", "no successful checks", "merged", "closed" or "not found" as red.

## CI outcome block

Fill in [the CI outcome block](assets/ci-outcome-block.md) and print it once when the watch stops.

- Show every watched PR with its URL and final state from the outcome block.
- Show every fix with its SHA, the check it fixed, its layer, where it propagated, and any fix PR opened and linked.
- List answered threads awaiting human resolution, outstanding trusted threads, excluded threads, the stop reason and the result of reviewing the fix commits.
- Report poll-wait minutes and working minutes as two separate figures.
- Print no money or token figure.
