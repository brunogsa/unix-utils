# Unreviewed commits and the description refresh

Read this in §6.2, after §6 applied the fixes or §4.2 left nothing to apply, and only with a recorded `<REVIEWED>`.

## List the unreviewed commits

The unreviewed commits are the ones `git log --format='%h %s' <REVIEWED>..HEAD` prints, which are this run's own fix commits; with none, the list reads `none`.
- Why: the legs reviewed `<REVIEWED>`, so a commit landed after it has no review yet.

Append `## Unreviewed commits` with that list to the verdict, rewriting it through `~/.claude/scripts/write-atomically.py`.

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

- A skill caller's run, an absent PR or a declined confirmation pushes nothing, writes no description, exits as it would anyway, and the verdict lists the pending refresh.

- A push by hand runs none of this, so the description's stamp keeps the old SHA and the PR head differing from it shows the stale state.
