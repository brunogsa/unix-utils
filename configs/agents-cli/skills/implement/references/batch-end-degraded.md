# Degraded section of the review package

Use this section when preparing the §8.4 package in `batch-end-review.md`.

`implement` calls a module directly only to claim tracker issues (§3.4). Collect the remaining module failures from task subagent reports.

When an opt-in module fails mid-task, the subagent follows the user's fallback procedure and reports the failure.

For each report, include these details in the package's **Degraded** section.

- Name the failed module.
- Identify the affected task.
- Describe the fallback procedure used without the module.

When no subagent reported a degradation, the section reads `N/A - no module was in play`.
