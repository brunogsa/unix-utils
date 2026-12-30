# Keep the developer's requested checkout

Only on explicit request, keep a separate checkout for the developer. Pin the original HEAD and verify ownership before provisioning.

For a new checkout, use [git-worktrees](../../git-worktrees/SKILL.md) to reserve, create and inspect a task branch at that commit. Record the original integration branch as its destination. Keep this checkout and reservation for the requested handoff.

Use the existing checkout operation to provision the plan and optional spec. Supply both roots and required relative paths. Include only explicitly authorized secrets. Hold on missing inputs or conflicts.

Record the path for the batch report. Never adopt or remove a checkout the developer supplied. Reserve disposable PR and task checkouts separately and never fall back to the developer's checkout.
