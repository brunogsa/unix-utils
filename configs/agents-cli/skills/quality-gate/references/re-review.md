# Re-review: review only what changed since the stamp

In §3, record `<REVIEWED>` and [collect intent](intent-sources.md) first.

## 1. Find the stamp and classify it

The stamp is a `Reviewed commit: <sha>` line.

- **Your own branch with an open PR.** Run `python3 scripts/pr-review-stamp.py read <body-file>` on the PR description. It reads the hidden completion marker, with the legacy section as fallback.
  Fall back to the newest complete verdict for the branch in CWD if there is no stamp or open PR.

- **A colleague's PR.** [PR review's checkpoint discovery](../../pr-review/SKILL.md) restores a complete verdict from a previous run for the same repository and PR.

  If the remote review includes a completion marker, it can supply a signed stamp identifying the reviewer. If no complete verdict matches the remote stamp, follow the missing-verdict rule below.
  Suppress duplicate comments for posted findings.

A complete verdict has the stamp and `## Unreviewed commits`. To exclude interrupted runs, check the end of the file, then write that section last in one editor operation.

Use a complete `Review scope: intent only` verdict for the range and intent fingerprint.
Read the latest earlier complete code verdict for code findings and receipts.
PR review restores both files when available.

Without a stamp, run the full review in §3 through §6.2.

When you find a stamp, use the table to decide what to review.

| State | Check | Run |
|---|---|---|
| Usable | `git cat-file -e <stamp>^{commit}` succeeds and `git merge-base --is-ancestor <stamp> <REVIEWED>` succeeds | re-review, from step 2 |
| Commit missing | `git cat-file -e` fails, as after a force-push that dropped it | Run a full first review. Report the missing reviewed commit in the verdict. |
| Left the history | The commit exists but `git merge-base --is-ancestor` fails, as after a rebase or history rewrite | Run a full first review. In `## Unreviewed commits`, say `<stamp>` left the history and list the whole branch as unreviewed with `git log --format='%h %s' <BASE_REF>..<REVIEWED>`. |
| Verdict missing | The previous verdict file is gone and the stamp came from elsewhere | Run a full first review. Name the missing verdict file in the new verdict. |

- For a full review from this table, report the missing input and suppress findings already posted.
  Posted comments survive history rewrites.

## 2. Nothing to review

If `<REVIEWED>` matches the stamp, intent is unchanged and no writes are pending, skip code legs and a second guide.
Print `head <short SHA> already reviewed` only if no Important context finding is new. Pending writes include description refreshes and finding posts.

- For `pr-review`, check the previous verdict's proof inventory and metric availability against the current policy.
  When required evidence changed, rerun the affected legs at this head.

  Keep the record of posted findings so you can avoid posting unchanged findings twice.

- For an intent-only checkpoint, compare pending writes from both verdicts against the receipts for what was posted.

- Compare the available PR title and description's `## Context` section with the `Intent:` digest in the saved stamp. Use `shasum -a 256` on the same inputs as the stamped run.
  - A confirmed difference means the run's goal changed, so run a full review at `<REVIEWED>`, the same commit.

  - When those inputs are unavailable or there is no open PR, skip the digest comparison. A source retrieval error alone is insufficient evidence of an intent change.

- If you can skip code legs but have a new Important context finding, include it in the verdict and report. Use normal duplicate checks on a colleague's PR.

  - Compare the finding's fingerprint with `Intent context: <digest>` from the prior complete verdict.
    Compute SHA-256 of compact ASCII JSON with no trailing line break in the form `[missing_need, [[role, ref], ...]]`. Use a Boolean for `missing_need`.
    Sort and deduplicate role and source ID pairs. Omit error text so changes in timeout messages do not create findings.

  - A missing or changed fingerprint means a new context finding. A match reuses the prior finding and pending writes. A confirmed intent change still requires a full code review.

## 3. The new diff

Give [shared context preparation](../../prepare-review-context/SKILL.md) the reviewed stamp as the comparison start and the pinned base tip as `--exclude-through`. The resulting `diff.patch` excludes commits imported from the base branch and retains conflict-resolution edits.

When the prepared context records `has_changes: false`, skip code legs. Carry any new intent finding to the verdict and let §6.2 advance the stamp.

## 4. What the legs report

Give every leg `<RUN_DIR>/context/diff.patch` as the code to review, with `<BASE_REF>` for context.

- Report findings on lines inside the new diff at any severity.

- Report incorrect behavior outside the new diff only if it rates Important. Mark it `outside the new diff`.
  - For example, an old line might drop a record when its id is null.
  - The bug could ship if no one reports it. The marker attributes the missed defect to the run that reviewed `<stamp>`.

- Never report a Recommended or Nit issue outside the new diff.
  - Nitpicking old lines turns a re-review into a second full review.

- Keep earlier findings and posted PR comments out of the new-finding count.
  - Give the merge agent the previous complete verdict, any earlier code verdict it needs and the posted comment bodies. Match findings by defect, ignoring line or wording differences.

  - If a defect persists at `<REVIEWED>`, report it once as `not fixed` and name the earlier finding. Exclude it from the repeat count.

  - A finding the previous verdict records as posted counts as reported even when its comment was deleted.

- Apply the same rules on every re-review. Use the new diff to set the scope each time.
