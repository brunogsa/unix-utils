# Unreviewed commits and the description refresh

Read this in §6.2 with `<REVIEWED>` and `<FINAL_HEAD>`. Use the SHA from final validation as `<FINAL_HEAD>`. When nothing applied, use `<REVIEWED>`.

## List the unreviewed commits

List `git log --format='%h %s' <REVIEWED>..<FINAL_HEAD>`. With no commits the list reads `none`.
- Why: the legs reviewed `<REVIEWED>`, so a commit landed after it has no review yet.

Append `## Unreviewed commits` with that list to the verdict, using one Edit or apply_patch operation that checks the current end of the file.

## Refresh the PR description

Refresh the description only when the developer invoked `/quality-gate` directly, confirmed publication and has an open PR for the branch (`gh pr view --json number,body`).
Invocations through skills such as `/pr-review` or `/implement`'s batch-end step never qualify.
- When the developer starts an auto-solve run with their own `--auto`, that flag confirms the push and description refresh. Report both in §7.

- When the developer passes `--auto --report-only`, leave the refresh pending. In this combination `--auto` controls prompts.

- Without `--auto`, ask the developer once to confirm the push and the write together, and do neither on a decline.
  - Why: the description lists commits as unreviewed on the PR, so writing it without pushing them describes a head the PR does not have.

- Leave the refresh pending when another skill passes `--auto`. Only the developer can confirm publication on this command.
  - Why: `/implement` passes `--auto` from an interview answer about auto-fixing, which never asked the developer to publish to the PR.

- This step owns the push. §6 still calls `address-verdicts` outside stack mode, where it never pushes.

- Obtain the [risk rating](../../rate-change-risk/SKILL.md) for the final pinned comparison.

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

- Right before the push, re-read the PR state with `gh api repos/{owner}/{repo}/pulls/<n> --jq '{state, merged, merge_commit_sha}'`.
  - Why: the gate can run for over an hour, so a PR open at the start can be merged or closed by the time §6.2 runs.

- When that read shows the PR merged or closed, push nothing and write no description.
  - Why: a push to a merged PR's branch never reaches the base, and a quiet "pending" reads as nothing lost.

  - §7 opens with the merged-or-closed warning in `final-report.md` and offers a follow-up PR from the base branch, never creating it.

  - This outcome is distinct from "no PR exists": that PR shipped, or was dropped, without the fixes.

- After confirmation, verify local HEAD still equals `<FINAL_HEAD>`. If it moved, hold publication and report why.

- Push the pinned commit to the PR head branch with a normal fast-forward push using `git push origin '<FINAL_HEAD>^{commit}:refs/heads/<PR head branch>'` with literal values.
  This pins the push even if another process changes the local branch.

- Before writing the description, verify that the PR head still equals `<FINAL_HEAD>`. If it moved, report the observed SHA and hold the refresh.
  Build the description from the same pinned commit range.

- Write the verified body after saving the verdict and checking the published head. Use the REST command and readback from `gh-cli-usage`.

- A skill caller's run, an absent PR, a declined confirmation or a failed push writes no description, and the verdict lists the pending refresh.

- Whenever fix commits stay unpushed, §7 states it as a warning, never as a neutral "pending".
  - Why: the developer reads the report and merges, and "pending" never told them the fixes were missing from the PR.

  - The warning names the count of local-only commits and says that merging the PR now ships without them.

- A manual push skips these steps. The stamp retains its old SHA, so the mismatch with the PR head reveals the stale description.
