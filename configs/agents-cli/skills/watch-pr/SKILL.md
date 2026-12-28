---
name: watch-pr
description: "Watch PRs. Push base updates and CI fixes, and address trusted review threads by default. Use --no-auto-solve to skip review threads. Optionally follow a named GitHub Actions deploy after merge."
---

# Watch PR

## Usage

`/watch-pr [PR...] [--no-auto-solve] [--deploy-workflow <workflow>] [--resume]`

- With no PR, watch the current branch's PR and its entire stack. Standalone watches also include every layer of any explicitly selected PR's stack.
- Use [resuming a watch](#resuming-a-watch) with `--resume` to re-enter a running watch.
- Auto-solve defaults on. `--no-auto-solve` disables it. `address-pr-comments` and `implement` pass their existing choice.
- With `--deploy-workflow`, name the default branch's GitHub Actions deploy workflow and target one PR (default current). Otherwise, including external deployments, resume implement's after-deploy steps on "merged" or "deployed".

## Start statement

Warn in every watch's first message that closing the session ends polling.

## Scripts

Use the [classifier](scripts/classify-checks.py), [timing helper](scripts/watch_timing.py) and [per-PR state](scripts/watch_state.py). Follow [saving review progress](references/review-threads.md#saving-review-progress) on every write. See [watch tests](scripts/tests/) for expected behavior.

## Polling, clones and call failures

Reread before polling, after each turn and after compaction.

### Waiting between polls

- Before waiting or ending a turn, `write_state` with last push, previous poll end and any rate-limit pause.
- Before each poll use `is_poll_due`. Wait `POLL_MIN_AGE` (4 minutes) from the later timestamp and honor rate-limit resets. Keep the original four-hour deadline.
- If no poll fits, wait only until the deadline and apply stop rules. Never call GitHub past it.
- When waiting, follow [Codex foreground waits](references/codex.md) in Codex or [Claude Code scheduling](references/claude-code.md) in Claude Code.

### Resuming a watch

After wakeup or compaction, restore watch state using `read_state` before checking due time.

### Starting a watch

- Run `configs/agents-cli/scripts/prune-runtime.py` on `skills/watch-pr/watch-state/` and `skills/watch-pr/clones/`, then sweep this watch's clones to avoid stale branches.
- Validate requested PRs with `start_watch` before state creation. Only confirmed absence makes `pr_exists` return `False`.
- Pass prior state when available to `start_new_watch`. Reset limits, reviewed SHAs and start time. Preserve review progress, open fix PRs, propagation and assigned reasons.
- Immediately remove merged or closed PRs. Include state and URL in the outcome.

### Merges left in progress

Start every poll by cleaning interrupted operations in each watch clone with `git merge --abort` or `git cherry-pick --abort` as applicable.

After a teammate force-push with no pending local commit, move the anchor to origin's new head next poll without counting a rewrite.

### Poll order and final verification

For each open PR, finish [branch verification](#verify-and-update-the-pr-branch), enabled trusted [threads](#review-threads) and configured GitHub checks in order. Wait for each before proceeding.

Pass branch result, thread completion (`opted out` if disabled) and current-head CI to `classify_watch_result`.

- Pending branch or thread work overrides green CI. Preserve final branch or call failure reasons for stop rules.
- After fix review, immediately before success, recheck configured head checks and required checks. Have `address-pr-comments` recheck enabled threads, then reread live head, base and mergeability.

- Any head or base change throughout requires fresh branch verification. Changed threads require repeating `address-pr-comments`, CI and final snapshot verification. Carry work over on schedule within deadline.

### Judging a poll's checks

Call `classify_pr` per current head with configured check runs and commit statuses. Allow 45 minutes for absent checks. Supply missing REST fields first to prevent `KeyError`.

- Set each check run's `workflow_path` to the workflow run's `path` from `GET /repos/{owner}/{repo}/actions/runs?head_sha=<sha>` matching `check_suite_id` to `check_suite.id`. Use an empty string without a workflow, e.g. third-party checks.

- For the head's `pushed_at`, use watch push time or first recorded observation of externally pushed SHAs. Commit dates can predate pushes.
- Pass `rerun_keys`, `known_cause_keys` and `earlier_heads_had_checks` as `history`. Rerun every check in `rerun`, adding its key to `rerun_keys`.
- Preserve both key lists across heads unless the caller clears them. Keys are `(app id, workflow path, check name)`.
- For red `fix: true`, follow [fix routing](#fix-routing).

Read `gh pr checks <pr> --repo <base-repo> --required --json name,state,bucket,link`. Expected or running checks stay pending. Require [passing head evidence](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) even on empty results or 404.

When required failures block green heads, inspect current runs. Verify test-merge commits against pinned head and base before reproduction.

Route actionable failures through [CI fix routing](references/fix-routing.md). Otherwise report `required check failed` with name and URL.

### Clones and the developer's working tree

Keep every fetch, fix, merge, commit and push in the watch clone under `skills/watch-pr/clones/` to protect local edits.

### Call failures

Follow [retry rules](references/poll-call-failures.md) before retrying failed calls or assigning final status.

### Verify and update the PR branch

Work bottom-up, advancing only after finishing each unmerged layer or leaving solely human action. After pushing to a lower layer, fetch its current head before inspecting children.

Treat the watched repo as the base. Before threads or CI, read `headRepository`, `headRepositoryOwner`, `headRefName`, `headRefOid`, `baseRefName`, `baseRefOid`, `state`, `mergeable` and `mergeStateStatus` with `gh pr view --repo <base-repo> --json`.

Read [merge states](https://docs.github.com/en/graphql/reference/pulls) and [update rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches). Use `classify_mergeability`. Unknown stays pending. `BEHIND` requires a base update. `CONFLICTING` or `DIRTY` means conflict.

Report confirmed human actions separately. Drafts, missing approvals and unresolved conversations can block mergeable branches.

### Updating the branch

For required updates or conflicts, follow [branch update checks](references/branch-update.md). Every push invalidates prior thread and check results for that PR. Verify mergeability again before proceeding.

## Fix routing

On any check failure read [CI fix routing](references/fix-routing.md) before fixing. Repair actionable failures.

## Pushes, conflicts and the test guard

Read [push and conflict handling](references/push-and-conflicts.md) before the first fix, commit, push or merge and again before the next such action after compaction.

## Review threads

With auto-solve, read [thread handling](references/review-threads.md) each poll start and after compaction. Require a fresh [claim](references/review-threads.md#tracking-replies) per send or retry by `address-pr-comments --auto --in-watch`. Keep final completion checks read-only.

Otherwise skip threads and report each open thread count on green. Still review branch and CI commits.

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

With `--deploy-workflow`, follow [deployment tracking](references/deploy.md) from initialization through every poll, including after merge or removal. At the all-green stop, keep polling an open target until merge or deadline.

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
