# Re-review: review only what changed since the stamp

In §3, record `<REVIEWED>` and [collect intent](intent-sources.md) first.

## 1. Find the stamp and classify it

The stamp is a `Reviewed commit: <sha>` line.

- **Your own branch with an open PR.** Run `python3 scripts/pr-review-stamp.py read <body-file>` on the PR description. It reads the hidden completion marker, with the legacy section as fallback.
  Fall back to the newest complete verdict for the branch in CWD if there is no stamp or open PR.

- **A colleague's PR.** [PR review's checkpoint discovery](../../pr-review/SKILL.md)
  restores a complete verdict from a prior run for the same repository and PR. It can also supply an
  attributable signed review stamp when the remote review includes a completion marker. Follow the
  missing-verdict rule below if a remote stamp has no matching complete verdict. Posted findings
  suppress duplicate comments.

A complete verdict has the stamp and `## Unreviewed commits`. Write that section last in a single editor operation against the checked file ending to exclude interrupted runs.

Use a complete `Review scope: intent only` verdict for the range and intent fingerprint.
Read the latest earlier complete code verdict for code findings and receipts.
PR review restores both files when available.

Without a stamp, run the full review in §3 through §6.2.

With a stamp, classify it:

| State | Check | Run |
|---|---|---|
| Usable | `git cat-file -e <stamp>^{commit}` succeeds and `git merge-base --is-ancestor <stamp> <REVIEWED>` succeeds | re-review, from step 2 |
| Commit missing | `git cat-file -e` fails, as after a force-push that dropped it | full first review; the verdict says the reviewed commit was missing |
| Left the history | the commit exists, `git merge-base --is-ancestor` fails, as after a rebase or a history rewrite | full first review; `## Unreviewed commits` says `<stamp>` left the history and lists the whole branch, `git log --format='%h %s' <BASE_REF>..<REVIEWED>`, as unreviewed |
| Verdict missing | the previous verdict file is gone and the stamp came from elsewhere | full first review; the verdict names the verdict file as missing |

- For a full review from this table, report the missing input and suppress findings already posted.
  Posted comments survive history rewrites.

## 2. Nothing to review

When `<REVIEWED>` matches the stamp and intent is unchanged, skip code legs and a second guide if no writes are pending. Print `head <short SHA> already reviewed` only if no Important context finding is new. Pending writes include description refreshes and finding posts.

- For `pr-review`, check the previous verdict's proof inventory and metric availability against the current policy.
  When required evidence changed, rerun the affected legs at this head.
  Retain the posting ledger to deduplicate unchanged findings.

- For an intent-only checkpoint, reconcile pending writes from both verdicts with posted receipts.

- Compare the available PR title and description's `## Context` section with the `Intent:` digest in the saved stamp. Use `shasum -a 256` on the same inputs as the stamped run.
  - A confirmed difference means the run's goal changed, so run a full review at `<REVIEWED>`, the same commit.

  - When those inputs are unavailable or there is no open PR, skip the digest comparison. A source retrieval error alone is insufficient evidence of an intent change.

- If the code legs can be skipped but a new Important context finding remains, include it in the
  verdict and report. Use the normal duplicate checks when reviewing a colleague's PR.

  - Compare the finding's fingerprint with `Intent context: <digest>` from the prior complete verdict.
    Compute SHA-256 of compact ASCII JSON with no trailing line break, shaped as
    `[missing_need, [[role, ref], ...]]`. Use a Boolean for `missing_need`. Sort and deduplicate the
    role and source ID pairs. Leave out error text so changing timeout messages do not create findings.

  - A missing or changed fingerprint means a new context finding. A match reuses the prior finding
    and its pending writes. A confirmed change in intent still calls for a full code review.

## 3. The new diff

Give [shared context preparation](../../prepare-review-context/SKILL.md) the reviewed stamp as the comparison start and the pinned base tip as `--exclude-through`. The resulting `diff.patch` excludes commits imported from the base branch and retains conflict-resolution edits.

When the prepared context records `has_changes: false`, skip code legs. Carry any new intent finding to the verdict and let §6.2 advance the stamp.

## 4. What the legs report

Give every leg `<RUN_DIR>/context/diff.patch` as the code to review, with `<BASE_REF>` for context.

- Report findings on lines inside the new diff at any severity.

- Report a wrong-behavior bug outside the new diff only when it rates Important, marked `outside the new diff`.
  - Example: an old line that drops a record on a null id.
  - Why: an Important bug left unreported because no one touched its line ships; the mark lets the capture count it as an escape of the run that reviewed `<stamp>`.

- Never report a Recommended or Nit issue outside the new diff.
  - Why: a re-review that nitpicks old lines drifts into a second full review.

- Keep earlier findings and posted PR comments out of the new-finding count.
  - Give the merge agent the previous complete verdict, the earlier code verdict if needed, and the
    posted comments' bodies. Match findings by defect rather than line or wording.

  - A finding whose defect is still present at `<REVIEWED>` is reported once as `not fixed`, naming the earlier finding; that is not a repeat.

  - A finding the previous verdict records as posted counts as reported even when its comment was deleted.

- Apply the same rules on every re-review. Each new diff bounds the round.
