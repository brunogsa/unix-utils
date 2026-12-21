# Route pull request findings

Read the [merged report](../../../formats/review-report.md#merged-quality-gate-report) and the [standard finding body](../../../formats/finding/FORMAT.md#body-parts) when routing comments.

## Scope and location

- Send Scouts, Sides and Harness items to the pending review when the reviewed repository needs the fix. For cross-repo findings, include only the part affecting that repository.

- Place `[Pre-Existing]` immediately after the severity tag when the defect already exists on the default branch.

- If a cap limits how many PR findings can be staged, omit eligible `[Pre-Existing]` findings first. Keep the omitted findings and the reason in the verdict.

- Give each distinct issue its own draft comment, even when the comments use the same line.

- If a parent PR in the stack introduced the issue, use the regular finding label and name the parent PR as the place to fix it.

- If the issue falls outside the diff, comment on the first available line. Include the actual `path:line` in the comment. For context and tracker findings, follow [intent posting rules](intent-and-context-finding.md#post-the-context-finding).

## Local items

- Save findings about personal tools and other repositories in `<work dir>/pr-review-report_pr-<number>.md`, outside the clone.

- Include issues even if you don't know where to fix them.

- Give each item one bullet with its severity, location as `path:line`, the issue and the proposed fix.

- If the report write fails, print every item and fail the run.
