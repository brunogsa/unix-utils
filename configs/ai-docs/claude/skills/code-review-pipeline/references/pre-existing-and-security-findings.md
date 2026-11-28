# Pre-Existing and security findings

## Pre-Existing findings - defects the change did not introduce

A defect already on the default branch gets the tag `[<severity>][Pre-Existing][<lens>]`, such as `[Recommended][Pre-Existing][auto-review]`.

- Its body recommends a ticket and its own small PR cut from the default branch, and states that it never blocks delivery.
  - [Why] The change did not cause it, so fixing it inside this change would tie the fix to this change's release.

- Raise it only when it is Important or Recommended and sits in code the diff calls, changes or is called by.
  - [Example] A data-loss bug already on the default branch, in a function the diff now calls, is `[Important][Pre-Existing][auto-review]`.

- Tag a pre-existing data-loss bug Important with the marker, never Nit, even when the diff changes that code without making the bug worse.
  - [Why] A Nit is dropped from the findings, and a bug that deletes rows must stay visible.

- Do not raise it as a finding when it is a Nit, or when it sits in code the diff neither calls, changes nor is called by.
  - [Example] A pre-existing naming Nit in a function the diff calls, and a pre-existing Important bug in a module the diff never reaches, are both left out.

- This reach rule covers only defects a lens noticed on its own, never a TaskList item, which is converted whatever its reach.

- Count each defect a protect notices outside the diff's reach on the Dropped section's off-diff count line, such as `1 off-diff issues not raised`, and file no Scout for it.
  - [Why] The count shows the review looked, and a Scout would pull unrelated work into this change's TaskList.

- Raise a plain finding, with no `[Pre-Existing]` marker, when the diff makes an old defect worse or widens its reach, such as by routing newly-tainted input into it.
  - Anchor it at the added line that passes the input in, and name the old code's `path:line` in the body's first sentence.
  - [Why] The change now owns the risk, so the finding must block like any other and survive Wave 4's line filter.

## Security findings and native exclusions

The security review never drops a finding because the native `/security-review` excludes its class, such as a missing rate limit on a new public endpoint.

- [Why] That exclusion list tunes the native command's noise, while this review's own bar is the confirmation rule.

## Propose deleting a drifted doc before extending it

When a doc only restates what the code's types and signatures already say, and the diff left it out of date, suggest deleting it and repointing its inbound links before suggesting an addition to it.

Example: a package README whose snippets gained a `metricsPublisher` argument it never explains - delete the README, not document the argument.

Why: every addition is one more copy to keep in sync with the code, and the drift you found is proof nobody keeps it in sync.

## Output language matches the invoking context

Instructions and code examples: English. Output language: determined by the invoking context.

Why: code examples in non-English break copy-paste. But review prose must meet the author where they are - if the team works in Portuguese, the review is in Portuguese.
