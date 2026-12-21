# Step 5 - Apply post-push changes

Run these steps if the user requests a change after the push, step 4 finds an open PR, or a later change affects scope or a documented decision.

- **Fetch the current GitHub body first** with `gh pr view <n> --json body`. Save it to the file so the next push preserves manual edits.
  - If the branch already has a PR, save the live body separately. The composed file is the draft. The live body contains the review stamp and manual edits.

- **Load `doc-standards` before editing.** Only here does the main session write prose. Apply the density cap, BLUF ordering and collapse rules.
  - In steps 1 through 4, `pr-writer` and `pr-finalizer` load the skill and run their own checks. The main session verifies the resulting file.

- Render the shared evidence block at the new head using the published
  body and resolved sources. Preserve each proof's actual execution SHA.
  Remove any superseded standalone guide from the authored body.

- Run `/quality-gate render-review-stamp <body-file>`
  to keep the existing completed-review SHA and migrate the legacy section.
  If the new draft has no stamp, read the live body's stamp and pass it as `--reviewed` to render. The push cannot advance that SHA.

- Check the shared section with `pr-proof-section` in validation mode after the refresh.

- **Drop a checker's pasted output from `## Evidences` once CI's badge for it finished** -- the rule is in [`risk-and-evidence-rendering.md`](risk-and-evidence-rendering.md).
  - Write the badges file with verified execution SHAs and run `check-pr-evidence.py --ci-badges <that file>` on the refreshed body.

- **Edit only `pr_<slug>_pr<N>.final.md`.** Leave `.ideal.md` unchanged after publication.
  - Re-deriving the final body from it would discard the user's own edits, and nobody reads the ideal description after the push.

- **Confirm with the user before writing to GitHub.** You can revise a local edit without notifying reviewers.
  - Skip this confirmation when the caller passed its approval, per the caller-passed answers rule in step 1 of [`SKILL.md`](../SKILL.md).

- Apply the [GitHub Markdown submission checks](../../gh-cli-usage/SKILL.md) to the edited body against the saved live body before confirmation.
- **Never use `gh pr edit --body-file` to update an existing PR.** Use the REST command and mandatory read-back in `gh-cli-usage`.
  - Restating the command would be a third copy that drifts the next time GitHub changes the endpoint.

- **A scope or decision change updates the PR body and the linked Linear issue in the same step** -- find the issue through [`ticket-id.md`](ticket-id.md).
  - Confirm the issue's edit with the user like the body's.
  - Reviewers and teammates read the PR and ticket. Twice, the team had to request an update because one of them was stale.
  - `implement` already refreshes the description at batch end, so this entry covers a change made outside that refresh.
