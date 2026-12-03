# Polling, clones and call failures

Read this before the first poll, and again after a turn end or a compaction.

## Waiting between polls

- Save watch state before waiting, including the last push, previous poll end, and any rate-limit pause.

- Use `is_poll_due` in `scripts/classify-checks.py` to check both timestamps against `POLL_MIN_AGE` (4 minutes).

- Before each poll, check the due time, any rate-limit reset, and the original four-hour deadline.

  - If no poll can run by the deadline, wait only until the deadline and apply the stop rules.

  - A wakeup after the deadline makes no GitHub call.

- In Codex, keep the turn active and wait silently with `clock.sleep` or foreground shell `sleep`.

  - Wait at most 60 seconds per call and recheck the clock after each wakeup.

  - Run the next poll as soon as it is due and calls are allowed.

- In Claude Code, round the next eligible poll time up to a local cron minute.

  - When that minute is before the deadline, schedule the exact prompt `/watch-pr --resume` as a one-shot `CronCreate`.

  - On confirmed scheduling, end the turn with exactly `(_')> Next watch-pr poll scheduled.` so the Stop hook skips the alert.

  - If scheduling fails, is unavailable, or would wake at or after the deadline, use the same in-turn wait as Codex.

  - If a scheduled resume wakes early, finish the wait in that turn before calling GitHub.

- Closing the session ends the watch.

## Resuming a watch

After a wakeup or compaction, `--resume` restores state with `read_state` in `scripts/watch_state.py` before rechecking the due time.

## Starting a watch

- Run `prune-runtime.py` (at `configs/ai-docs/agents-cli/scripts/prune-runtime.py`) on `skills/watch-pr/watch-state/`, `skills/watch-pr/watch-locks/` and `skills/watch-pr/clones/`, then sweep the watch's own clones in `skills/watch-pr/clones/`.
  - Why: state, lock and clone files past retention pile up across watches, and a stale clone can hold an old branch.

- Build the new watch's state with `start_new_watch` in `scripts/watch_state.py`, passing the earlier watch's state when one exists.
  - It resets the round counters, the reviewed SHAs and the window start, and carries over the earlier watch's open fix PRs, carried layers and assigned reasons.

  - Why: a second watch gets fresh caps but reuses the first one's open fix PRs, so it never reopens a fix PR the first left open.

- Take the per-PR locks with `start_watch` in `scripts/watch_state.py`; it refuses a PR as "already watched" or "not found".

- When `/watch-pr` runs standalone on one layer of a stack, watch every layer of that stack.

- Pass every PR the watch locked to `release_watch` when the watch stops, per "Stop rules" in `SKILL.md`.

- Remove a merged or closed PR from the watched set immediately and report its state and URL in the outcome block.

## Poll order and final verification

- For each open PR, verify [branch mergeability](mergeability.md), complete [review threads](review-threads.md) when enabled, then evaluate configured GitHub checks. Start each step when its predecessor is ready.

- Work from the lowest watched stack layer upward. Every push invalidates earlier results for that PR.

- Use `classify_watch_result` with the branch result, thread completion (`opted out` when disabled), and current head CI.

- Keep the poll pending while branch or thread work is pending, even with green CI. Pass terminal branch or call failures to the stop rules with their own reason.

- After fix-commit review and immediately before a successful stop, re-read configured head checks and required check status.

- Have `address-pr-comments` recheck enabled threads after CI, then re-read the live PR head, base, and mergeability.

- Require the same head and base across final checks. If either SHA moved, repeat branch preflight.

- If the thread snapshot changed, repeat `address-pr-comments`, then recheck CI and the final snapshot.

- Use the normal schedule and deadline if work carries over.

## Judging a poll's checks

- Judge each PR with `classify_pr` in `scripts/classify-checks.py` using configured check runs and commit statuses on the current head. Fix actionable failures.
  - Pass the PR's `rerun_keys`, `known_cause_keys` and `earlier_heads_had_checks` as `history`.
  - Re-run each key in `rerun` and add it to `rerun_keys`. Route a red result with `fix: true` through [CI fix routing](fix-routing.md).
  - Save the state with `write_state` before waiting or ending the turn.
  - Both key lists persist across heads unless the caller clears them. The key is `(app id, workflow path, check name)`.

- GitHub's REST check-run items carry neither `workflow_path` nor `pushed_at`, and `classify_pr` raises `KeyError` without them, so add both before calling it.
  - `workflow_path` on each check run: the `path` of the workflow run (`GET /repos/{owner}/{repo}/actions/runs?head_sha=<sha>`) whose `check_suite_id` equals the check run's `check_suite.id`.

  - `workflow_path` on a check run from no workflow, such as a third-party app: an empty string.

  - `pushed_at` on the head: the time the watch pushed that commit, or else the time the watch first saw that head SHA, recorded in the watch state.
    - Why: a commit's own date can predate its push, which would make a fresh head look old enough to count as "no checks".

- Read `gh pr checks <pr> --repo <base-repo> --required --json name,state,bucket,link` for required check status. Keep expected or running checks pending.

- When a failed required check blocks a green head, inspect its current run. Before reproducing a test-merge failure, verify its commit corresponds to the pinned head and base.

- Send actionable failures to [CI fix routing](fix-routing.md). Otherwise, report `required check failed` with the check name and URL.

- Require passing evidence on the head even if the required list is empty or returns 404. See [GitHub required check troubleshooting](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks).

## Clones and the developer's working tree

Do every fetch, fix, merge, commit and push in the watch's own clone under `skills/watch-pr/clones/` to preserve the developer's branch and uncommitted edits.

## Call failures

On a failed call, follow `poll-call-failures.md` before retrying or settling the PR.
