
### 9b. Review the published fixes

If `selected_reviews` is empty, continue to step 9c. Otherwise follow [the selected reviews](opt-in-gates.md#selected-reviews-in-step-9b).

### 9c. Merge forward into the direct child, only when asked (main)

Merge forward only if the developer requested it in the invocation or conversation. Never prompt for it. `--auto` alone cannot enable it.
The lowest PR merges next. Syncing children before their turn costs about 6 minutes of revalidation per PR on the integrator repo.

When asked, run `check-stack-merged-forward.py <n> --json`. On exit 1, load [`references/stack-merge-forward.md`](stack-merge-forward.md).
Follow "How far to walk" and merge this PR's branch into its direct child PR only.

Under `--in-watch`, merge only when requested and only if the watch includes the child.

### 9d. Watch CI after the last push (main)

Step 0 also asks "Watch CI after pushing?" The default is yes.

- Under `--auto` with no flag answering it, take the default yes and ask nothing.
- Under `--in-watch`, the toggle is no, so no watch starts.

If the answer is yes, start `watch-pr` on this PR only after the last push.
Use step 9c's merge-forward push when requested, otherwise step 8's push. Skip the watch if the run pushed nothing.

- Pass `watch-pr` the auto-solve mode this run used.
  - A run with `--auto` starts a watch with auto-solve on.

  - A run without it starts a watch with auto-solve off, which addresses no review thread.

  - This keeps the watch from posting replies when the developer chose to review them by hand.
