
### 9b. Optional refactor + auto-review tails (main, when step 1d's toggle is on)

When the toggle is off, skip to step 9c. Otherwise load [`references/opt-in-gates.md`](opt-in-gates.md).

### 9c. Merge forward into the direct child, only when asked (main)

Skip this step unless the developer asked for a merge forward in the invocation or the conversation. Never ask it, and `--auto` never turns it on. Why: in a stack the next PR to merge is the lowest one, so syncing children costs a re-validation each (about 6 minutes on the integrator repo) for PRs not yet next.

When asked, run `check-stack-merged-forward.py <n> --json`. When it exits 1, load [`references/stack-merge-forward.md`](stack-merge-forward.md) and merge this PR's branch into its direct child PR only, never further down the stack, per that reference's "How far to walk" section.

Under `--in-watch`, perform a requested merge only if that child belongs to
the watched set.

### 9d. Watch CI after the last push (main)

Step 0 also asks one toggle in its call, "Watch CI after pushing?", default yes.

- Under `--auto` with no flag answering it, take the default yes and ask nothing.
- Under `--in-watch`, the toggle is no, so no watch starts.

On yes, and only after the last push, start `watch-pr` on this PR. That is step 9c's merge-forward push when the developer asked for one, else step 8's push. A run that pushed nothing starts no watch.

- Pass `watch-pr` the auto-solve mode this run used.
  - A run with `--auto` starts a watch with auto-solve on.

  - A run without it starts a watch with auto-solve off, which addresses no review thread.

  - Why: the developer who chose to review every reply by hand never gets a watch that posts replies unasked.
