# Unreviewed commits and the description refresh

Read this in §6.2 with `<REVIEWED>` and `<FINAL_HEAD>`. Use the SHA from final validation as `<FINAL_HEAD>`. When nothing applied, use `<REVIEWED>`.

## List the unreviewed commits

List `git log --format='%h %s' <REVIEWED>..<FINAL_HEAD>`. With no commits the list reads `none`.
- Why: the legs reviewed `<REVIEWED>`, so a commit landed after it has no review yet.

Append `## Unreviewed commits` with that list to the verdict, rewriting it through `~/unix-utils/configs/ai-docs/agents-cli/scripts/write-atomically.py`.

## Refresh the PR description

Refresh the PR description only when all three hold: the developer started this run with their own `/quality-gate` command, never through a skill caller such as `/pr-review` or `/implement`'s batch-end tail; an open PR exists for the branch (`gh pr view --json number,body`); and the developer confirmed.
- With `--auto` in the developer's own `/quality-gate` command, that flag is the confirmation: push the branch's fix commits and write the refreshed description without asking, and §7 lists both.
  - Why: `--auto` never prompts, so asking left the refresh with no outcome and the PR stale; the developer typing `--auto` is the consent the prompt would have collected.

- Without `--auto`, ask the developer once to confirm the push and the write together, and do neither on a decline.
  - Why: the description lists commits as unreviewed on the PR, so writing it without pushing them describes a head the PR does not have.

- A skill caller's `--auto` never counts as the confirmation, since the developer did not type it on this command: the refresh stays pending.
  - Why: `/implement` passes `--auto` from an interview answer about auto-fixing, which never asked the developer to publish to the PR.

- The push is this step's own, not `address-verdicts`': `address-verdicts` keeps its rule of never pushing outside stack mode, and §6 still calls it that way.

- The refresh rewrites `## Unreviewed commits`: its first line `Reviewed commit: <REVIEWED>`, then the list. Every other section stays as it is, except the evidence rewrite below.

- Write it after the verdict file, never before, and take the REST command and read-back from the `gh-cli-usage` skill.
  - Why: a crash before the description write then leaves the old stamp, so the next run lists the crashed run's commits as unreviewed instead of trusting a review that never finished.

- The refresh also rewrites the risk section so it shows the tier this run used for `<REVIEWED>`, per "Risk tier" in `run-count-and-flags.md`.

- The refresh also rewrites the leg output inside `## Evidences`: this run's own block, and each proof attached to a manual scenario.
  - Never touch create-pr's automated-coverage line or a manual scenario's own text, and leave the revert steps as create-pr wrote them.

- The evidence rewrite also drops a checker's pasted output once CI's badge for it finished, per `create-pr/references/risk-and-evidence-rendering.md`.
  - Write the badges file from `gh pr checks` and run `check-pr-evidence.sh --ci-badges <that file>` on the rewritten body, as that file says.

- Re-read the description's stamp right before writing. When it differs from `<REVIEWED>` and `git merge-base --is-ancestor <REVIEWED> <stamp>` succeeds, a newer run stamped a later commit: leave the description untouched.
  - That covers the stamp, the unreviewed list, the evidence and the risk section alike, so they all stay as the newer run wrote them.

  - Why: an older run that finishes last would otherwise move the stamp back onto a commit the newer run already reviewed past.

- Right before the push, re-read the PR state with `gh api repos/{owner}/{repo}/pulls/<n> --jq '{state, merged, merge_commit_sha}'`.
  - Why: the gate can run for over an hour, so a PR open at the start can be merged or closed by the time §6.2 runs.

- When that read shows the PR merged or closed, push nothing and write no description.
  - Why: a push to a merged PR's branch never reaches the base, and a quiet "pending" reads as nothing lost.

  - §7 opens with the merged-or-closed warning in `final-report.md` and offers a follow-up PR from the base branch, never creating it.

  - This outcome is distinct from "no PR exists": that PR shipped, or was dropped, without the fixes.

- Verify the local HEAD still equals `<FINAL_HEAD>` after confirmation. If it
  moved, hold publication and report why.

- Push the pinned commit to the PR head branch with a normal fast-forward push,
  `git push origin '<FINAL_HEAD>^{commit}:refs/heads/<PR head branch>'`, with literal values.
  This pins the push even if another process changes the local branch.

- Before writing the description, check that the PR still has `<FINAL_HEAD>`
  as its head. If it moved, report the observed SHA and hold the refresh.
  Build the description from the same pinned commit range.

- A skill caller's run, an absent PR, a declined confirmation or a failed push writes no description, and the verdict lists the pending refresh.

- Whenever fix commits stay unpushed, §7 states it as a warning, never as a neutral "pending".
  - Why: the developer reads the report and merges, and "pending" never told them the fixes were missing from the PR.

  - The warning names the count of local-only commits and says that merging the PR now ships without them.

- A push by hand runs none of this, so the description's stamp keeps the old SHA and the PR head differing from it shows the stale state.
