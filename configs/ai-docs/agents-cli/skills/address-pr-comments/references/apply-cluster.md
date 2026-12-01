
## Step 7: Per-cluster commits (main, applied clusters only)

If the tails are on, record `BATCH_BASE_SHA` before the first commit. Follow step 7's baseline instruction before applying any cluster.

### Group behavior changes

Take ready clusters in plan order. Group consecutive behavior clusters only when their
dependencies are committed, their production and test paths are disjoint, and
one runner can check all target files with the same options and fixtures.
Overlap includes files found by the PR-wide sweep. End the group at a dependency,
overlap, incompatible fixture, or a prose or refactor cluster. Keep plan order.

Dispatch one `tdd-coder` per group, with one unit per cluster, using
`caller-commits: true` in an isolated worktree at the current HEAD. Pass each cluster's
rule, sites, regression test and allowed paths. Pass one focused verification command
covering the group's combined test files. The worker runs shared RED and GREEN and
returns each unit's tests, actual changed paths, status and evidence.
It leaves its edits unstaged and uncommitted. A single eligible behavior cluster uses the
same contract with one unit.

Before accepting the result, compare the worker's base SHA and working-tree diff
(including any new files) with its report. Accept only green units with complete evidence
and attributable, disjoint changes. A missing unit, unowned change, or unverifiable diff
holds the affected units. When attribution is ambiguous, hold the group. Retry held units
individually in fresh worktrees at the then-current HEAD, or report them pending if that
still fails. Preserve a successful unit only when its patch and proof stand on their own.

Transfer accepted edits by cluster in plan order. Check the destination has the expected
HEAD (the group base plus previously accepted cluster commits), clean cluster paths, and
an empty index before each transfer. Hold any transfer whose diff differs from the
accepted patch. Run the focused check if earlier commits change any of its inputs.
If dirty changes touch an owned path or affect verification inputs, hold that
cluster for the existing dirty-tree handling. Independent clusters can proceed.
Keep user edits outside the transfer and the index.

### Commit each applied cluster

Main owns the per-cluster commits. For each eligible `apply` cluster, **in plan order**:

1. Check that the edits cover every entry of the cluster's `sites`, including the PR-wide
   sweep. Locate sites by content because earlier commits shift lines. Use the accepted
   worker patch for behavior changes. Main handles other edits with their usual checks.

   A site whose content no longer matches is skipped and listed in step 10.

2. Stage **only** files relevant to this cluster - see `commit-standards` for the `git add` rules.

3. Commit using `commit-standards` (via a skill load, the glossary's "load a skill"), titling it `<type>(<scope>): <cluster title>`.

   Its body lists the cluster's comment URLs under an `Addresses:` block and its edited sites under a `Sites:` block.

   Leave a blank line between the `Addresses:` label and its first URL - commitlint reads a URL's `#discussion_r…` fragment as an issue reference that starts the footer, and warns `footer-leading-blank` when no blank line precedes it.

4. Capture the commit SHA into the cluster's tasklist metadata and the run-state file as a list, since the fix verification below can add commits, and step 9's reply links every one.

   Mark the cluster's command sub-steps done.

If a cluster's edits touch files outside its scope (drift), always split them into a separate `[Drift]` commit per the `task-breakdown` skill and list it in step 10's report. The user is away, and a separate commit stays revertable.

Record elapsed apply time, ready behavior groups and units per group, shared RED/GREEN
rounds, individual retries, and clusters committed or held for step 10.
