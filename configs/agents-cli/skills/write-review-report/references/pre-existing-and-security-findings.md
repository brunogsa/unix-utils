# Pre-Existing and security findings

## Automatic quality gates

Apply [task standards](../../task-standards/SKILL.md) before filtering by goal or reach. Compare identical inputs on the pinned base and reviewed revision. Use the immediate PR parent for a stack. Report only the new or worsened behavior as a regression under the [anchoring rule](#anchor-regressions) below.

For unchanged in-goal defects preserve `[Pre-Existing]` for separate selection. Keep unrelated inherited defects and uncertain origins outside the verdict. Include the off-diff count for unrelated discoveries. Preserve pending Scouts with their evidence.

Return discovery evidence separately to the coordinator, including discoveries after the snapshot. Give both revisions, inputs, results, location, impact, goal and any missing evidence. The coordinator files or updates pending Scouts, preserving unrelated inherited behavior even when the change worsens it. Reviewers stay read-only within their output contract. Preserve all publication restrictions.

## Other callers

Mark inherited findings `[<severity>][Pre-Existing][<lens>]`. Apply the [severity rubric](../../../formats/finding/FORMAT.md#severity) and the caller's publication rules.

- Recommend a ticket and a separate small PR from the default branch. Explain that inherited behavior alone leaves delivery eligibility intact. Mandatory check failures still block.
  - Fixing an unrelated defect in this change ties the fix to its release.

- Report only Important or Recommended defects in code that the change modifies or calls, or in code that calls the changed code.
  - Example. A data-loss bug already on the default branch, in a function the diff now calls, is `[Important][Pre-Existing][auto-review]`.

- Even if the change touches the affected code without worsening a pre-existing data-loss bug, mark the bug Important with the marker. Never rate it Nit.
  - A Nit is dropped from the findings, and a bug that deletes rows must stay visible.

- Omit Nits and defects in code that the change neither modifies nor calls and that does not call the changed code.
  - Example. A pre-existing naming Nit in a function the diff calls, and a pre-existing Important bug in a module the diff never reaches, are both left out.

- Apply this rule about affected code only to defects a reviewer finds independently. Always convert TaskList items, wherever they occur.

- Count each unrelated defect on the Dropped section's off-diff count line, such as `1 off-diff issues not raised`.
  - Return evidence to the coordinator for pending Scouts. Keep local tracking separate from publication.

## Anchor regressions

For every caller, report a normal finding without `[Pre-Existing]` if the change worsens an old defect or exposes more users, inputs or code paths. For example, it may pass newly untrusted input.

Anchor the finding at the added line that passes the input in, and name the old code's `path:line` in the body's first sentence. Apply the usual blocking rules and Wave 4's line filter.

## Security findings and native exclusions

The security review must never drop a finding just because the built-in `/security-review` skips that category. One example is a new public endpoint without a rate limit.

- The native exclusions reduce noise in that command. This review uses its own confirmation rule.

## Propose deleting a drifted doc before extending it

If the change makes a document outdated and it only repeats types and signatures, first suggest deleting it and redirecting links that point to it.

For example, suppose a package README repeats signatures and its snippets gained a `metricsPublisher` argument it never explains. Suggest deleting the README before documenting the argument.

Each addition duplicates code details. The outdated text shows how easily the copies can diverge.

## Output language matches the invoking context

Write instructions and code examples in English. Use the language appropriate to the review request for the review itself.

English examples let authors copy code directly. If the team works in Portuguese, write the review in Portuguese.
