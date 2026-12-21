# Pre-Existing and security findings

## Pre-Existing findings - defects the change did not introduce

A defect already on the default branch gets the tag `[<severity>][Pre-Existing][<lens>]`, such as `[Recommended][Pre-Existing][auto-review]`.

- Recommend a ticket and a separate small PR from the default branch. State in the body that the defect never blocks delivery.
  - [Why] Fixing an unrelated defect in this change ties the fix to its release.

- Report only Important or Recommended defects in code that the change modifies or calls, or in code that calls the changed code.
  - [Example] A data-loss bug already on the default branch, in a function the diff now calls, is `[Important][Pre-Existing][auto-review]`.

- Even if the change touches the affected code without worsening a pre-existing data-loss bug, mark the bug Important with the marker. Never rate it Nit.
  - [Why] A Nit is dropped from the findings, and a bug that deletes rows must stay visible.

- Omit Nits and defects in code that the change neither modifies nor calls and that does not call the changed code.
  - [Example] A pre-existing naming Nit in a function the diff calls, and a pre-existing Important bug in a module the diff never reaches, are both left out.

- Apply this rule about affected code only to defects a reviewer finds independently. Always convert TaskList items, wherever they occur.

- Count each unrelated defect a reviewer finds on the Dropped section's off-diff count line, such as `1 off-diff issues not raised`. File no Scout.
  - [Why] The count shows the review looked, and a Scout would pull unrelated work into this change's TaskList.

- Report a normal finding without `[Pre-Existing]` if the change worsens an old defect or makes it affect more users, inputs or code paths, for example by passing in newly untrusted input.
  - Anchor it at the added line that passes the input in, and name the old code's `path:line` in the body's first sentence.
  - [Why] The change introduces risk, so the finding must block as usual and pass Wave 4's line filter.

## Security findings and native exclusions

The security review must never drop a finding just because the built-in `/security-review` skips that category. One example is a new public endpoint without a rate limit.

- [Why] The native exclusions reduce noise in that command. This review uses its own confirmation rule.

## Propose deleting a drifted doc before extending it

If the change makes a document outdated and it only repeats types and signatures, first suggest deleting it and redirecting links that point to it.

For example, suppose a package README repeats signatures and its snippets gained a `metricsPublisher` argument it never explains. Suggest deleting the README before documenting the argument.

Each addition duplicates code details. The outdated text shows how easily the copies can diverge.

## Output language matches the invoking context

Write instructions and code examples in English. Use the language appropriate to the review request for the review itself.

English examples let authors copy code directly. If the team works in Portuguese, write the review in Portuguese.
