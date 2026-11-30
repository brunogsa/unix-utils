
## Step 7: Per-cluster commits (main, applied clusters only)

If step 1d's toggle is on, capture `BATCH_BASE_SHA=$(git rev-parse HEAD)` before the first commit below - step 9b's tails review this range. If step 0's "Repo-green gate after changes?" is on, capture the repo-green baseline now, before the first cluster edit - see [`references/opt-in-gates.md`](opt-in-gates.md).

For each `apply` cluster, **in the plan's order**:

1. Edit every entry of the cluster's `sites`, not only the commented lines. Locate each by its content, not its line number - earlier cluster commits shift lines.

   A site whose content no longer matches is skipped and listed in step 10.

2. Stage **only** files relevant to this cluster - see `commit-standards` for the `git add` rules.

3. Commit using `commit-standards` (via a skill load, the glossary's "load a skill"), titling it `<type>(<scope>): <cluster title>`.

   Its body lists the cluster's comment URLs under an `Addresses:` block and its edited sites under a `Sites:` block.

   Leave a blank line between the `Addresses:` label and its first URL - commitlint reads a URL's `#discussion_r…` fragment as an issue reference that starts the footer, and warns `footer-leading-blank` when no blank line precedes it.

4. Capture the commit SHA into the cluster's tasklist metadata and the run-state file as a list, since the fix verification below can add commits, and step 9's reply links every one.

   Mark the cluster's command sub-steps done.

If a cluster's edits touch files outside its scope (drift), always split them into a separate `[Drift]` commit per the `task-breakdown` skill and list it in step 10's report. The user is away, and a separate commit stays revertable.
