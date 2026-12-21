# Polling, clones and call failures

Read this before the first poll, after each turn ends and after each compaction.

## Waiting between polls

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

## Resuming a watch

After a wakeup or compaction, `--resume` restores state with `read_state` in `scripts/watch_state.py` before rechecking the due time.

## Starting a watch

- Run `configs/agents-cli/scripts/prune-runtime.py` on `skills/watch-pr/watch-state/` and `skills/watch-pr/clones/`, then sweep the watch's own clones.
  - Old state and clone files accumulate past the retention period. A stale clone can still contain an old branch.

- Validate requested PRs with `start_watch` in `scripts/watch_state.py` before creating their state. The `pr_exists` lookup returns `False` only when GitHub confirms the PR is missing.

- Build the new watch's state with `start_new_watch` in `scripts/watch_state.py`, passing the earlier watch's state when one exists.
  - It resets round counters, reviewed SHAs and the start time. It keeps open fix PRs, records of which layers received each fix, and assigned reasons.

  - This gives the new watch fresh limits without creating duplicate fix PRs.

- When `/watch-pr` runs standalone on one layer of a stack, watch every layer of that stack.

- Remove a merged or closed PR from the watched set immediately and report its state and URL in the outcome block.

## Poll order and final verification

- For each open PR, verify [branch mergeability](mergeability.md), complete [review threads](review-threads.md) when enabled, then evaluate configured GitHub checks. Wait until each step is ready before starting the next.

- Work from the lowest watched stack layer upward. Every push invalidates earlier results for that PR.

- Give `classify_watch_result` the branch result, thread completion status (`opted out` when disabled) and CI results for the current head.

- Keep the poll pending while branch or thread work remains, even with green CI. Pass final branch or call failures to the stop rules with their own reasons.

- After reviewing fix commits and immediately before declaring success, recheck the configured checks on the head and the status of required checks.

- Have `address-pr-comments` recheck enabled threads after CI, then re-read the live PR head, base, and mergeability.

- Require the same head and base throughout the final checks. If either SHA changes, repeat branch verification.

- If the thread snapshot changed, repeat `address-pr-comments`, then recheck CI and the final snapshot.

- Use the normal schedule and deadline if work carries over.

## Judging a poll's checks

- Judge each PR with `classify_pr` in `scripts/classify-checks.py` using configured check runs and commit statuses on the current head. Fix actionable failures.
  - Pass the PR's `rerun_keys`, `known_cause_keys` and `earlier_heads_had_checks` as `history`.
  - Rerun the check for each key in `rerun` and add the key to `rerun_keys`. For a red result with `fix: true`, follow [CI fix routing](fix-routing.md).

  - Save the state with `write_state` before waiting or ending the turn.
  - Both key lists persist across heads unless the caller clears them. The key is `(app id, workflow path, check name)`.

- GitHub's REST check-run items omit `workflow_path` and `pushed_at`. Add both before calling `classify_pr` to avoid a `KeyError`.
  - Set each check run's `workflow_path` to the `path` of the workflow run (`GET /repos/{owner}/{repo}/actions/runs?head_sha=<sha>`) whose `check_suite_id` matches the check run's `check_suite.id`.

  - Use an empty string for `workflow_path` if no workflow produced the check, as with a third-party app.

  - Set the head's `pushed_at` to the time the watch pushed the commit. If the watch didn't push it, use the first time the watch recorded that SHA.
    - The commit date may precede the push, making a new head look old enough to count as "no checks".

- Read `gh pr checks <pr> --repo <base-repo> --required --json name,state,bucket,link` for required check status. Keep expected or running checks pending.

- When a failed required check blocks a green head, inspect its current run. Before reproducing a test-merge failure, verify its commit corresponds to the pinned head and base.

- Send actionable failures to [CI fix routing](fix-routing.md). Otherwise, report `required check failed` with the check name and URL.

- Require passing evidence on the head even if the required list is empty or returns 404. See [GitHub required check troubleshooting](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks).

## Clones and the developer's working tree

Do every fetch, fix, merge, commit and push in the watch's own clone under `skills/watch-pr/clones/` to preserve the developer's branch and uncommitted edits.

## Call failures

If a call fails, follow `poll-call-failures.md` before retrying or assigning the PR its final status.
