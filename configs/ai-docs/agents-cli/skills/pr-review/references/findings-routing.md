# Route pull request findings

## Scope and location

- Route Scouts, Sides and Harness items whose fix lands in the reviewed repository to its pending review. A cross-repo finding contributes only its part about the reviewed repository.

- Use `[Pre-Existing]` when the defect already exists on the default branch.

- When a stack parent introduced it, use the regular finding label and name the parent PR as the place to fix it.

- For an off-diff finding, use the first commentable line and put the real `path:line` in the body. For context and tracker anchors follow [intent posting rules](intent-and-context-finding.md#post-the-context-finding).

## Local items

- Put personal-tooling and other-repo findings in `<work dir>/pr-review-report_pr-<number>.md`, outside the clone.

- Include items whose fix location is unknown.

- Give each one bullet with severity, target as `path:line`, issue and proposed fix.

- A report write failure prints every item and makes the run fail.
