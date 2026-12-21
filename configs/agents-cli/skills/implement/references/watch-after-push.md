# Watch CI after the last push

Read at §1.2 when stating the watch defaults, at §8.4 step 6 once the package has printed, and at §2.3 when a leftover state file has phase `watching`.

## The two questions and their flags

State both defaults in §1.2 without asking. Explicit developer choices and flags override them.

- **Watch CI after pushing** by default. `--no-watch` disables it and `--watch` enables it.
- **Watch auto-solve** addresses review threads during the watch by default. `--no-watch-auto-solve` disables it and `--watch-auto-solve` enables it.
  - Auto-solve is independent of quality-gate auto-fix. Disabling auto-fix alone still allows auto-solve.
  - Read this setting only when watching.

- With `--auto` and no watch flags, watch with auto-solve by default and ask nothing.

## When no watch starts

- The developer disabled watching.
  - The run finishes with no watch and no CI outcome block, and writes phase `presented` at §8.4 step 7.

- `get-push-route.py` prints `by-hand`. This route runs no remote CI.

- A unit with `pr.wanted: false` adds no PR to the watched set, even when its branch push starts CI.
  - Why: there is no PR to watch or report.

  - A run where no unit has a PR to watch starts no watch.

## What the watch covers and when it starts

- Start one watch per run, after the run's last push and after the last unit's review package prints.
  - The developer can read the package while checks run. Watching between units would delay the next unit.

- Watch every PR the run opened or updated, including each stacked layer and earlier units in PR-label runs.
  - Record each PR number under `## Artifacts` in `notes.md` as §8.4 opens it. Earlier units' state files are gone by the end of the last unit.

- Apply this rule even if the run halts.
  - A run that halts at its second PR still watches the first PR, and starts the watch after the halt message prints.
  - A fix to a lower PR propagates up the stack, per `watch-pr`.

## Running it

- Run `watch-pr` nested, on the watched set, with the auto-solve answer above.
  - `watch-pr`'s own first message says that closing the session ends the watch.

- Set the last unit's `phase` to `watching` before the first poll.
  - The Stop hook releases on any phase other than `tasks`, `gates` and `tails`, and a watch ends with its session anyway.

- Write `presented` (or `halted`, on a halted run) only after `watch-pr` prints its CI outcome block.
  - Then dispose of the state file as §8.4 step 7 does.

## An interrupted watch

A leftover state file whose phase is `watching` means the session closed before the watch ended.

- The next `/implement` that finds it reports the watch as "interrupted", before anything else.
  - List every fix commit the watch pushed that its state does not list as reviewed (`reviewed_shas`), by SHA, as not yet reviewed.

- Then write phase `presented` and dispose of the state file as §8.4 step 7 does.
  - Never push, restart the watch or resume work. The developer can run `/watch-pr` to watch those PRs again.

- A leftover state file in any other phase stays stale, per §2.3.
