# Batch-end - native mode: link the stack

Require `Mode: native` in the plan's PR Breakdown per "Stack mode" in [`pr-awareness.md`](pr-awareness.md).
Run this step only when [`batch-end-pr.md`](batch-end-pr.md) just created the PR for the run's last label. Otherwise skip it.

## Register the whole chain as a GitHub native stack

```bash
gh stack link
```

Check `gh stack link --help` first because the preview extension's flags may change. Run the command from the topmost branch.
It registers the existing PRs with GitHub without local tracking or pushes. Each PR already targets its parent.

Link last to prevent GitHub from rebasing a branch while the run still writes to it. GitHub leaves unlinked classic PRs alone.

**On link failure, switch to merge mode and continue.** This is the only exception to [`batch-end-pr.md`](batch-end-pr.md)'s halt rule for a failed PR dispatch.
Set `Mode: merge` in the plan and record the change in the package.
The PRs already target the correct branches and remain a classic stack. Linking can fail if the repo lacks preview access or the extension version changed.

After linking, GitHub handles updating branches on top of one another. Follow [`stacked-prs.md`](stacked-prs.md) for native stacks. Sync first and never merge stack branches.
