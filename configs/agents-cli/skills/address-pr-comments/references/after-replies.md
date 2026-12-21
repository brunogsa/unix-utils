### 9b. Review the published fixes

If `selected_reviews` is empty, continue to step 9c. Otherwise run [the selected reviews](opt-in-gates.md#selected-reviews-in-step-9b).

### 9c. Merge into the direct child only on request

The main session merges forward only if the developer requested it in the invocation or conversation. Never prompt for it. `--auto` alone cannot enable it.

The lowest PR merges next. Updating children before their turn costs about 6 minutes of revalidation per PR in the integrator repo.

Under `--in-watch`, the watch must also include the child.

When asked, run `check-stack-merged-forward.py <n> --json`. On exit 1, follow "How far to walk" in [stack merge instructions](stack-merge-forward.md). Merge this PR's branch into its direct child PR only.

### 9d. Watch CI after the last push

Use the saved answer to "Watch CI" from step 0. With `--auto`, default to Yes without prompting. With `--in-watch`, always skip the watch.

Skip the watch if the answer is No or the run pushed nothing. Otherwise the main session starts `watch-pr` on this PR after the last push in step 9c or, if there was no merge push, step 8.

- With `--auto`, leave auto-solve on.

- Without `--auto`, pass `--no-auto-solve` so the watch skips review threads and leaves replies to the developer.
