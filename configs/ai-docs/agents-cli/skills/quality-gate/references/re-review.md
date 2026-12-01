# Re-review: review only what changed since the stamp

In §3, record `<REVIEWED>` and [collect intent](intent-sources.md) first.

## 1. Find the stamp and classify it

The stamp is a `Reviewed commit: <sha>` line.

- **Your own branch with an open PR.** Read `## Unreviewed commits` in the PR description first.
  Fall back to the newest complete verdict for the branch in CWD if there is no stamp or open PR.

- **A colleague's PR.** [PR review](../../pr-review/SKILL.md) copies the newest complete verdict
  from `/tmp/pr-review-<number>.prev-*/repo/` into its fresh clone. Quality-gate reads its stamp there.
  PR review leaves the description untouched and uses posted findings to suppress duplicate comments.

A complete verdict has the stamp and `## Unreviewed commits`. Write that section last with `write-atomically.py` to exclude interrupted runs.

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

The new diff is what `git log -p --cc --reverse <stamp>..<REVIEWED> --not <BASE_REF>` prints, written to `<RUN_DIR>/rereview.diff`.

- Why: `--not <BASE_REF>` drops the commits a base-branch merge brought in.
  - `--cc` shows a merge commit as its conflict-resolution edits alone.

- A `rereview.diff` with no `diff --` line means only base merges landed since the stamp.
  - Run no code leg. Write that the new diff is empty and carry any new Important context finding to the verdict.

  - Let §6.2 write the stamp with `<REVIEWED>` as its commit.
  - Why: nothing new was reviewable, but the stamp must still move or every later run would re-list those merges.

## 4. What the legs report

Give every leg `<RUN_DIR>/rereview.diff` as the code to review, with `<BASE_REF>` for context.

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
