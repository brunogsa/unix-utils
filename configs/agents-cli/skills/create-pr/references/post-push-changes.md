# Step 5 - Apply post-push changes

Run these steps if the user requests a change after the push, step 4 finds an open PR, or a later change affects scope or a documented decision.

- **Fetch the current GitHub body first** with `gh pr view <n> --json body`. Save it to the file so the next push preserves manual edits.
  - If the branch already has a PR, save the live body separately. The composed file is the draft. The live body contains the review stamp and manual edits.

- **Load `doc-standards` before editing.** Only here does the main session write prose. Lead with the main point, respect the density limit and follow the rules for collapsed sections.
  - In steps 1 through 4, `pr-writer` and `pr-finalizer` load the skill and run their own checks. The main session verifies the resulting file.

- Use the published body and selected sources to rebuild the shared evidence block at the new head. Keep each proof's actual execution SHA. Remove any standalone guide the block replaces.

- Run `/quality-gate render-review-stamp <body-file>` to keep the completed review’s SHA and migrate the old section.
  - If the new draft lacks a stamp, pass the live body’s stamp as `--reviewed` when rendering. A push cannot advance the reviewed SHA.

- Check the shared section with `pr-proof-section` in validation mode after the refresh.

- **Remove a checker's pasted output from `## Evidences` once its CI badge shows a final verdict.** Follow [`risk-and-evidence-rendering.md`](risk-and-evidence-rendering.md).
  - Write the badges file with verified execution SHAs and run `check-pr-evidence.py --ci-badges <that file>` on the refreshed body.

- **Edit only `pr_<slug>_pr<N>.final.md`.** Leave `.ideal.md` unchanged after publication.
  - Rebuilding the final body from the ideal description would discard the user's edits. Nobody reads the ideal description after the push.

- **Confirm with the user before writing to GitHub.** You can revise a local edit without notifying reviewers.
  - Skip confirmation if the caller already approved the update, as described in step 1 of [`SKILL.md`](../SKILL.md).

- Apply the [GitHub Markdown submission checks](../../gh-cli-usage/SKILL.md) to the edited body against the saved live body before confirmation.
- **Never use `gh pr edit --body-file` to update an existing PR.** Use the REST command and mandatory read-back in `gh-cli-usage`.
  - Copying the command here would leave a third version to update when GitHub changes the endpoint.

- **When scope or a decision changes, update the PR body and linked Linear issue in the same step.** Find the issue through [ticket selection](../SKILL.md#ticket-selection).
  - Ask the user to confirm the issue edit just as you would for the PR body.
  - Reviewers and teammates read the PR and ticket. Twice, the team had to request an update because one of them was stale.
  - `implement` already refreshes the description at batch end. This rule covers changes outside that refresh.
