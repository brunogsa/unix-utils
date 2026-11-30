# Polling, clones and call failures

Read this before the first poll, and again after a turn end or a compaction.

## Contents

- Waiting between polls
- Resuming a watch
- Starting a watch
- Judging a poll's checks
- Clones and the developer's working tree
- Call failures

## Waiting between polls

- Wait between polls with a one-shot `CronCreate` of `/watch-pr --resume`, then end the turn.
  - Why: a turn that stays open through a 45-minute wait holds the session, so each poll starts in its own turn.

  - Example: poll 1 ends, the watch records its state, schedules the cron for the due time and ends the turn; poll 2 starts in the new turn the cron opens.

- Set the cron time from `is_poll_due` in `scripts/classify-checks.py`.
  - A poll is due only when the last push and the previous poll's end are each at least `POLL_MIN_AGE` (45 minutes) old.
  - Why: a push or a poll that is younger than that leaves its checks too fresh to judge.

- Under Codex, which has no `CronCreate`, record the state, end the turn, and tell the developer the exact time to type `$watch-pr --resume`.
  - Why: the repo supports both tools, and a manual re-entry at the due time keeps the no-spanning-turn rule where no scheduler exists.

- `CronCreate` fires only while the session is running and idle, so a closed session ends the watch, as the start statement says.

## Resuming a watch

- `--resume` re-enters a watch after a turn end or a compaction by reading the watch's state with `read_state` in `scripts/watch_state.py`.
  - Why: the state file is the only thing that survives a turn end, so the resumed watch must hold nothing in memory.

- A resumed watch behaves at its next poll exactly as it would have with no break.

## Starting a watch

- Run `prune-runtime.py` (at `configs/ai-docs/agents-cli/scripts/prune-runtime.py`) on `skills/watch-pr/watch-state/`, `skills/watch-pr/watch-locks/` and `skills/watch-pr/clones/`, then sweep the watch's own clones in `skills/watch-pr/clones/`.
  - Why: state, lock and clone files past retention pile up across watches, and a stale clone can hold an old branch.

- Build the new watch's state with `start_new_watch` in `scripts/watch_state.py`, passing the earlier watch's state when one exists.
  - It resets the round counters, the reviewed SHAs and the window start, and carries over the earlier watch's open fix PRs, carried layers and assigned reasons.

  - Why: a second watch gets fresh caps but reuses the first one's open fix PRs, so it never reopens a fix PR the first left open.

- Take the per-PR locks with `start_watch` in `scripts/watch_state.py`; it refuses a PR as "already watched" or "not found".

- When `/watch-pr` runs standalone on one layer of a stack, watch every layer of that stack.
  - Example: with a 3-layer stack and `/watch-pr` naming layer 2, the watched set holds layers 1, 2 and 3, and the stack is done only once all 3 are green.

- Pass every PR the watch locked to `release_watch` when the watch stops, per "Stop rules" in `SKILL.md`.

- A PR that merged or closed during the watch leaves the watched set at once and is reported as merged or closed.
  - Example: of 2 watched PRs, one merged after the first poll leaves the set.

  - The outcome block then shows it as merged with its URL.

## Judging a poll's checks

- Judge each PR with `classify_pr` in `scripts/classify-checks.py`, from the head commit's check runs.
  - Pass the PR's `rerun_keys`, `known_cause_keys` and `earlier_heads_had_checks` as `history`.
  - Re-run each key in the result's `rerun` and add it to `rerun_keys`; route `fix: true` per `references/fix-routing.md`.
  - Save the state with `write_state` before ending the turn.
  - A key is `(app id, workflow path, check name)` with no head SHA, and the code never clears either list, so both persist across heads unless the caller clears them.

- GitHub's REST check-run items carry neither `workflow_path` nor `pushed_at`, and `classify_pr` raises `KeyError` without them, so add both before calling it.
  - `workflow_path` on each check run: the `path` of the workflow run (`GET /repos/{owner}/{repo}/actions/runs?head_sha=<sha>`) whose `check_suite_id` equals the check run's `check_suite.id`.

  - `workflow_path` on a check run from no workflow, such as a third-party app: an empty string.

  - `pushed_at` on the head: the time the watch pushed that commit, or else the time the watch first saw that head SHA, recorded in the watch state.
    - Why: a commit's own date can predate its push, which would make a fresh head look old enough to count as "no checks".

- Never let the required-checks list make a PR green by itself.
  - Why: that list can return 404 or be empty, and either would pass a PR whose head has failing or missing checks.

## Clones and the developer's working tree

- Never change, commit from, or switch the developer's working tree; do every fetch, fix, merge and push in the watch's own clone under `skills/watch-pr/clones/`.
  - Why: the developer's checkout may sit on another branch with uncommitted edits the watch must not touch.

  - Example: after the watch pushes 2 fix commits, the developer's checkout keeps its branch, its HEAD and its uncommitted edits.

## Call failures

Check the failure kind in this order.

- An auth failure from `gh` on a PR (a 403 with no rate-limit signal): the PR leaves the watched set at once, with no retry, settled red "auth failure".

- A permission prompt that blocks a call: the PR is reported red "infra failure: permission prompt blocked <command>", naming the blocked command.

- The watch's own `gh` or `git` call failing on a network drop, a timeout, an HTTP 5xx or a rate limit: retry it once.
  - Run the retry right away for a one-off failure such as a 502.

  - When the retry fails too, the PR leaves the watched set, red "infra failure: <error>".

  - A rate limit pauses every call of the watch until after its reset time, and the PR that hit it ends red "infra failure: rate limit", never "auth failure".

- Fetching origin failing on its first try and on its retry: every PR that depends on that fetch leaves the watched set, each red "infra failure: <error>" naming that error.
  - Why: the one failed fetch is the shared cause, so each dependent PR reports it instead of waiting on a poll that cannot read origin.

- Any other `gh` or `git` call failure: the PR leaves at once, with no retry, red "infra failure: <error>" naming its error.
  - Example: a 404 on a gone branch, a 422 on fix PR creation, a push a branch-protection rule refuses, or a git call on a dirty tree.

  - A push rejected because the branch moved on origin is not a failure; `references/push-and-conflicts.md` owns that rule.

- A failed PR creation, comment post or push: check whether the first try already landed before trying again.
  - Why: a dropped response can hide a call GitHub did complete, and a blind retry opens a second fix PR or posts a second link comment.

  - Example: a fix PR creation whose response dropped mid-call finds the PR already created, so the retry opens no second PR and posts no second link comment.
