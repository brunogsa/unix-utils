# Pre-Existing and security findings

## Pre-Existing findings - defects the change did not introduce

A defect already on the default branch gets the tag `[<severity>][Pre-Existing][<lens>]`, such as `[Recommended][Pre-Existing][auto-review]`.

- Recommend a ticket and a separate small PR from the default branch. State in the body that the defect never blocks delivery.
  - [Why] Fixing an unrelated defect in this change ties the fix to its release.

- Raise it only when it is Important or Recommended and sits in code the diff calls, changes or is called by.
  - [Example] A data-loss bug already on the default branch, in a function the diff now calls, is `[Important][Pre-Existing][auto-review]`.

- Tag a pre-existing data-loss bug Important with the marker, never Nit, even when the diff changes that code without making the bug worse.
  - [Why] A Nit is dropped from the findings, and a bug that deletes rows must stay visible.

- Do not raise it as a finding when it is a Nit, or when it sits in code the diff neither calls, changes nor is called by.
  - [Example] A pre-existing naming Nit in a function the diff calls, and a pre-existing Important bug in a module the diff never reaches, are both left out.

- Apply the reach rule only to defects a lens finds independently. Convert TaskList items regardless of reach.

- Count each defect a review lens finds beyond the diff's reach on the Dropped section's off-diff count line, such as `1 off-diff issues not raised`. File no Scout.
  - [Why] The count shows the review looked, and a Scout would pull unrelated work into this change's TaskList.

- Raise a plain finding, with no `[Pre-Existing]` marker, when the diff makes an old defect worse or widens its reach, such as by routing newly-tainted input into it.
  - Anchor it at the added line that passes the input in, and name the old code's `path:line` in the body's first sentence.
  - [Why] The change now owns the risk, so the finding must block like any other and survive Wave 4's line filter.

## Security findings and native exclusions

The security review never drops a finding because the native `/security-review` excludes its class, such as a missing rate limit on a new public endpoint.

- [Why] The native exclusions reduce noise in that command. This review uses its own confirmation rule.

## Propose deleting a drifted doc before extending it

If the diff makes a document outdated and it only repeats types and signatures, first suggest deleting it and redirecting its inbound links.

For example, suppose a package README repeats signatures and its snippets gained a `metricsPublisher` argument it never explains. Suggest deleting the README before documenting the argument.

Each addition duplicates code details. The outdated text shows how easily the copies can diverge.

## Output language matches the invoking context

Write instructions and code examples in English. Match the review language to the invoking context.

English examples let authors copy code directly. If the team works in Portuguese, write the review in Portuguese.
