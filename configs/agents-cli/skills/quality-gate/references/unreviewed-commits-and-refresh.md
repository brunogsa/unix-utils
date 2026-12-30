# Refresh the PR description

## Confirm publication

Refresh the description only when the developer invoked `/quality-gate` directly, confirmed publication and has an open PR for the branch (`gh pr view --json number,body`).
Invocations through skills such as `/pr-review` or `/implement`'s batch-end step never qualify.
- For [draft-only clearance](shared-validation.md#draft-pr-exception), require prior scoped authority for both writes. Reuse the interactive confirmation. Keep read-only runs pending. `--auto` alone cannot authorize this exception.

- Otherwise, when the developer starts an auto-solve run with their own `--auto`, that flag confirms the push and description refresh. Report both in §7.

- When the developer passes `--auto --report-only`, leave the refresh pending. In this combination `--auto` controls prompts.

- Without `--auto`, use one confirmation for the push and the write together. Ask only if still needed. Do neither on a decline.
  - The description lists unreviewed commits on the PR. Writing it without pushing them would describe a head the PR does not have.

- Leave the refresh pending when another skill passes `--auto`. Only the developer can confirm publication on this command.
  - `/implement` passes `--auto` based on the developer's answer about automatic fixes. That question never asked for permission to publish to the PR.

- Push only in this step. §6 calls `address-verdicts` outside stack mode, where it never pushes.

## Build and check the description

- Obtain the [risk rating](../../rate-change-risk/SKILL.md) for the exact final comparison.

- Pass the base, `<FINAL_HEAD>`, rating, intent, changed hunks, current body, agreed proof and published CI to [pr-proof-section](../../pr-proof-section/SKILL.md). Use its verified fragment and preserve each execution SHA and proof gap.

- Use `python3 scripts/pr-review-stamp.py render <body-file> --reviewed <REVIEWED>` to replace the legacy section with the hidden completion marker.
  Update the evidence and completion marker. During migration, remove the superseded guide block and preserve the rest of the body.

- Verify the refreshed body with the shared evidence checker at its displayed tier.

- Apply the [GitHub Markdown submission checks](../../gh-cli-usage/SKILL.md) to the exact refreshed body against the saved live description before the push.

- The evidence rewrite replaces pasted checker output with a finished badge for the same execution SHA, per `pr-proof-section`.
  - Write the badges file for same-SHA replacements and run `check-pr-evidence.py --ci-badges <that file>` on the rewritten body, as that file says.

- Reread the stamp just before writing. If it differs from `<REVIEWED>` and `git merge-base --is-ancestor <REVIEWED> <stamp>` succeeds, a newer run stamped a later commit. Leave the description untouched.
  - That covers the completion stamp and shared evidence together.

  - An older run finishing last could otherwise replace the newer stamp with an earlier commit.

## Verify the PR and publish

- Right before the push, re-read the PR state with `gh api repos/{owner}/{repo}/pulls/<n> --jq '{state, merged, merge_commit_sha, draft, head, base}'`.
  - The gate can run for over an hour. A PR open at the start could be merged or closed before §6.2 runs.

  - For [draft clearance](shared-validation.md#draft-pr-exception), verify the same open draft and pinned target before both push and refresh. Hold either write on any mismatch.

- When that read shows the PR merged or closed, push nothing and write no description.
  - Pushing to a merged PR's branch never brings those fixes into the base branch. Reporting only "pending" hides that loss.

  - §7 opens with the merged-or-closed warning in [the final report](../SKILL.md#7-close-with-a-report) and offers a follow-up PR from the base branch, never creating it.

  - Distinguish this from "no PR exists" because the PR shipped or was dropped without the fixes.

- After confirmation, verify local HEAD still equals `<FINAL_HEAD>`. If it moved, hold publication and report why.

- Push the pinned commit to the PR head branch with a normal fast-forward push using `git push origin '<FINAL_HEAD>^{commit}:refs/heads/<PR head branch>'` with literal values.
  This pins the push even if another process changes the local branch.

- Before writing the description, verify that the PR head still equals `<FINAL_HEAD>`. If it moved, report the observed SHA and hold the refresh.
  Build the description from the same pinned commit range.

- Write the verified body after saving the verdict and checking the published head. Use the REST command and readback from `gh-cli-usage`.

- A skill caller's run, an absent PR, a declined confirmation or a failed push writes no description, and the verdict lists the pending refresh.

- Whenever fix commits stay unpushed, §7 states it as a warning, never as a neutral "pending".
  - The developer could read "pending" and merge without knowing the PR lacks the fixes.

  - The warning names the count of local-only commits and says that merging the PR now ships without them.

- A manual push skips these steps. The stamp retains its old SHA, so the mismatch with the PR head reveals the stale description.

## Report publication

Report the applicable §6.2 outcome.
- `pushed <old SHA>..<new SHA> to <branch>; description written (completed review: <REVIEWED>)`, after publication succeeds.

- `description refresh: pending (<reason>)` if held with no local-only fix commits. Name the reason, including when an unattended report-only run leaves it pending.

- `WARNING: <n> fix commits exist only on the local branch; merging the PR now ships without them (<reason>)`.
  - Reasons include a skill caller's run, an unattended report-only run, a declined prompt, a failed push, or an absent PR.

- `WARNING: PR #<pr> merged (or closed) at <sha> without these <n> fix commits, which exist only on the local branch; offer: a follow-up PR from the base branch`.
  - It is §7's first line, used when §6.2's re-read finds the PR merged or closed.
