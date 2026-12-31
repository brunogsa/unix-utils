# Re-review a stamped change

Use this after [checking for a stamp](../SKILL.md#determine-review-scope).

Resume [shared review history](../../../formats/review-history.md) before consulting the stamp. A stamp records coverage. It cannot close defects, replace current checks or reset allowances.

## Repair rounds

Bypass stamp shortcuts. Preserve the initial reviewed SHA. Resume [preparation](prepare-and-dispatch.md#prepare-once) on the repaired revision, including fast checks.

Use [shared context](../../../internal-skills/prepare-review-context/SKILL.md) to build the [dispatch](../../../formats/review-history.md#dispatch).

Use `delta` when scope and criteria match. Check selected repairs of every severity and their effects on callers, dependencies and required checks. Require independent closure for each selected ID even with an empty diff. Preserve tier, run counts and review limits.

For each proposed skip, save paired input manifests for the preceding and current revisions. Compare actual source and dependency hashes, criteria, intent, affected callers, fixtures, check inputs and results. Include every requested repeat and verify each original passing report.

In `focus.unchanged_inputs` cite both manifests, the comparison and each original pass by specialist, round, revision and evidence path. A claim alone cannot establish equivalence. Mark every uncertain leg affected. Restore missing records or hold.

Only validated `dispatch.reviewers` mode `skip` permits omission. Preserve the original reports and repeat counts in history. Exclude skipped legs from current submissions, counts and failures.

Launch every other assigned run fresh. Always dispatch assigned `harness-reviewer` for the entire change. Preserve independent confirmation.

Apply [reviewer standards](../../reviewer-standards/SKILL.md) across discovery, confirmation, merge and triage. Exclude new non-Important findings on focused reviews. Carry prior findings in history. Never reselect unchanged items.

## Separate repeat requests

Apply the following stamp and reporting rules only to a separate review request.

| State | Check | Run |
|---|---|---|
| Usable | `git cat-file -e <stamp>^{commit}` succeeds and `git merge-base --is-ancestor <stamp> <REVIEWED>` succeeds | re-review, from step 2 |
| Commit missing | `git cat-file -e` fails, as after a force-push that dropped it | Run a full first review. Report the missing reviewed commit in the verdict. |
| Left the history | The commit exists but `git merge-base --is-ancestor` fails, as after a rebase or history rewrite | Run a full first review. In `## Unreviewed commits`, say `<stamp>` left the history and list the whole branch as unreviewed with `git log --format='%h %s' <BASE_REF>..<REVIEWED>`. |
| Verdict missing | The previous verdict file is gone and the stamp came from elsewhere | Run a full first review. Name the missing verdict file in the new verdict. |

- Report missing inputs and suppress posted duplicates.

## 2. Nothing to review

If `<REVIEWED>` matches the stamp, intent is unchanged, the policy and checks still match and no outstanding work or pending writes remain, skip code legs and a second guide.

Print `head <short SHA> already reviewed` only if no Important context finding is new. Pending writes include description refreshes and finding posts.

- For `pr-review`, check the previous verdict's proof inventory and metric availability against the current policy.
  When required evidence changed, rerun the affected legs at this head.

  Keep the record of posted findings so you can avoid posting unchanged findings twice.

- For an intent-only checkpoint, compare pending writes from both verdicts against the receipts for what was posted.

- Compare the available PR title and description's `## Context` section with the `Intent:` digest in the saved stamp. Use `shasum -a 256` on the same inputs as the stamped run.
  - A confirmed difference means the run's goal changed, so run a full review at `<REVIEWED>`, the same commit.

  - When those inputs are unavailable or there is no open PR, skip the digest comparison. A source retrieval error alone is insufficient evidence of an intent change.

- Report new Important context findings using colleague duplicate rules.

  - Compare the finding's fingerprint with `Intent context: <digest>` from the prior complete verdict.
    Compute SHA-256 of compact ASCII JSON with no trailing line break in the form `[missing_need, [[role, ref], ...]]`. Use a Boolean for `missing_need`.
    Sort and deduplicate role and source ID pairs. Omit error text so changes in timeout messages do not create findings.

  - A missing or changed fingerprint means a new context finding. A match reuses the prior finding and pending writes. A confirmed intent change still requires a full code review.

## 3. The new diff

Give [shared context preparation](../../../internal-skills/prepare-review-context/SKILL.md) the reviewed stamp as the comparison start and the pinned base tip as `--exclude-through`. The resulting `diff.patch` excludes commits imported from the base branch and retains conflict-resolution edits.

For `has_changes: false` with no open work, skip code legs. Carry new intent findings to §4.1 and require current evidence before advancing the stamp.

## 4. What the legs report

Give every leg `<RUN_DIR>/context/diff.patch` as the code to review, with `<BASE_REF>` for context.

- Report findings on lines inside the new diff at any severity.

- Report incorrect behavior outside the new diff only if it rates Important. Mark it `outside the new diff`.
  - For example, an old line might drop a record when its id is null.
  - The bug could ship if no one reports it. The marker attributes the missed defect to the run that reviewed `<stamp>`.

- Never report a Recommended or Nit issue outside the new diff.
  - Nitpicking old lines turns a re-review into a second full review.

- Exclude earlier findings and posted comments from new counts.
  - Supply the latest complete verdict, earlier code verdict and posted bodies. Match by defect.

  - If a defect persists at `<REVIEWED>`, report it once as `not fixed` and name the earlier finding. Exclude it from the repeat count.

  - A finding the previous verdict records as posted counts as reported even when its comment was deleted.

- Preserve IDs across posts. Report suggestions separately.
