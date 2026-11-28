# Watch CI after the last push

Read at §1.2 when stating the watch defaults, at §8.4 step 4 once the package has printed, and at §2.3 when a leftover state file has phase `watching`.

## The two questions and their flags

Both are stated defaults in §1.2, never asked, and a developer's choice or a flag overrides them.

- **Watch CI after pushing**: yes. `--no-watch` answers no, `--watch` answers yes.
- **Watch auto-solve** (address review threads during the watch): yes. `--no-watch-auto-solve` answers no, `--watch-auto-solve` answers yes.
  - It is its own answer, independent of the quality-gate's auto-fix choice: auto-fix no with this one yes still runs the watch with auto-solve on.
  - It is read only when the watch toggle is yes.

- `--auto` takes both defaults, so a run with `--auto` and no watch flag runs the watch with auto-solve on and asks nothing.

## When no watch starts

- The developer answered no to the watch toggle.
  - The run finishes as it did before this feature: no check, no CI outcome block, phase `presented` written at §8.4 step 5.

- `get-push-route.py` prints `by-hand`: no remote CI runs for that route.

- A unit with `pr.wanted: false` adds no PR to the watched set, even when its branch push starts CI.
  - Why: there is no PR to watch or report.

  - A run where no unit has a PR to watch starts no watch.

## What the watch covers and when it starts

- Start one watch per run, after the run's last push and after the last unit's review package prints.
  - Why: the developer reads the package while checks run, and a watch between two units would delay the next unit for nothing.

- The watched set is every PR the run opened or updated, across all units: each stacked layer's PR counts, and a PR-label run's earlier PRs count.
  - Record each PR's number in `notes.md` under `## Artifacts` as §8.1 opens it, because an earlier unit's state file is already disposed of when the last unit finishes.

- This holds on every end path.
  - A run that halts at its second PR still watches the first PR, and starts the watch after the halt message prints.
  - A fix to a lower PR propagates up the stack, per `watch-pr`.

## Running it

- Run `watch-pr` nested, on the watched set, with the auto-solve answer above.
  - `watch-pr`'s own first message says that closing the session ends the watch.

- Set the last unit's `phase` to `watching` before the first poll.
  - The Stop hook releases on any phase other than `tasks`, `gates` and `tails`, and a watch ends with its session anyway.

- Write `presented` (or `halted`, on a halted run) only after `watch-pr` prints its CI outcome block.
  - Then dispose of the state file as §8.4 step 5 does.

## An interrupted watch

A leftover state file whose phase is `watching` means the session closed before the watch ended.

- The next `/implement` that finds it reports the watch as "interrupted", before anything else.
  - List every fix commit the watch pushed that its state does not list as reviewed (`reviewed_shas`), by SHA, as not yet reviewed.

- Then write phase `presented` and dispose of the state file as §8.4 step 5 does.
  - Push nothing, start no watch, and resume nothing: a developer who wants the PRs watched again runs `/watch-pr`.

- A leftover state file in any other phase stays stale, per §2.3.
