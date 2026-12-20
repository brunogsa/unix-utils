# Step 5 - Apply post-push changes

Three entry points: a change the user asks for after the push, step 4 finding the branch already had an open PR, or a later change that alters the PR's scope or a decision its body states. In every case:

- **Pull GitHub's current body into the file first** -- `gh pr view <n> --json body`, so a hand-edit made there is not overwritten by the next push.
  - On the already-exists entry, save the live body separately. The composed file is the draft; the live body carries the review stamp and any manual edits.

- **Load the `doc-standards` skill before editing** -- this is the only prose the main session writes, so density cap, BLUF ordering, and collapse rules apply.
  - Steps 1-4 never need it: `pr-writer` and `pr-finalizer` each load it and own their own gates; step 4 only checks the artifact exists.

- Render the shared evidence block at the new head using the published
  body and resolved sources. Preserve each proof's actual execution SHA.
  Remove any superseded standalone guide from the authored body.

- Run `/quality-gate render-review-stamp <body-file>`
  to keep the existing completed-review SHA and migrate the legacy section.
  If the new draft has no stamp, read the live body's stamp and pass it as `--reviewed` to render. The push cannot advance that SHA.

- Check the shared section with `pr-proof-section` in validation mode after the refresh.

- **Drop a checker's pasted output from `## Evidences` once CI's badge for it finished** -- the rule is in [`risk-and-evidence-rendering.md`](risk-and-evidence-rendering.md).
  - Write the badges file with verified execution SHAs and run `check-pr-evidence.py --ci-badges <that file>` on the refreshed body.

- **Edit `pr_<slug>_pr<N>.final.md` only** -- the `.ideal.md` is deliberately left to drift once the PR exists.
  - Re-deriving the final body from it would discard the user's own edits, and nobody reads the ideal description after the push.

- **Confirm with the user before writing to GitHub** -- the local edit is cheap to revise; the pushed body notifies reviewers.
  - Skip this confirmation when the caller passed its approval, per the caller-passed answers rule in step 1 of [`SKILL.md`](../SKILL.md).

- Apply the [GitHub Markdown submission checks](../../gh-cli-usage/SKILL.md) to the edited body against the saved live body before confirmation.
- **Updating an existing PR's body: never use `gh pr edit --body-file`** - take the REST command and its mandatory read-back from the `gh-cli-usage` skill, which authors that hazard.
  - Restating the command would be a third copy that drifts the next time GitHub changes the endpoint.

- **A scope or decision change updates the PR body and the linked Linear issue in the same step** -- find the issue through [`ticket-id.md`](ticket-id.md).
  - Confirm the issue's edit with the user like the body's.
  - Reviewers and the team read the PR and the ticket, never the session notes; twice the stale one had to be requested.
  - `implement` already refreshes the description at batch end, so this entry covers a change made outside that refresh.
