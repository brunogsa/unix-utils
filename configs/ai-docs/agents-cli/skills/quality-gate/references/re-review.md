# Re-review: review only what changed since the stamp

Read this from §3 after recording `<REVIEWED>` and [collecting intent](intent-sources.md). A re-review uses the same command as a first review, `/quality-gate` on the branch or `/pr-review <pr-url>`.

## 1. Find the stamp and classify it

The stamp is a `Reviewed commit: <sha>` line. Its source depends on who owns the PR.

- **Your own branch with an open PR.** Read `## Unreviewed commits` in the PR description first.
  Fall back to the newest complete verdict for the branch in CWD if there is no stamp or open PR.

- **A colleague's PR.** [PR review](../../pr-review/SKILL.md) copies the newest complete verdict
  from `/tmp/pr-review-<number>.prev-*/repo/` into its fresh clone. Quality-gate reads its stamp there.
  PR review leaves the description untouched and uses posted findings to suppress duplicate comments.

A complete verdict has both the stamp and a `## Unreviewed commits` section. Quality-gate writes the section last through `write-atomically.py`, so a verdict from an interrupted run cannot advance the checkpoint.

If the newest complete verdict says `Review scope: intent only`, use it for the range and intent
fingerprint. Also read the latest earlier complete verdict without that scope line for code findings
and posting receipts. PR review restores both files when they exist. This preserves code history even
when an intent-only verdict advances the stamp past base-branch merges.

With no stamp anywhere this is a first review: run §3 to §6.2 as written, and say nothing about a stamp.

With a stamp, classify it:

| State | Check | Run |
|---|---|---|
| Usable | `git cat-file -e <stamp>^{commit}` succeeds and `git merge-base --is-ancestor <stamp> <REVIEWED>` succeeds | re-review, from step 2 |
| Commit missing | `git cat-file -e` fails, as after a force-push that dropped it | full first review; the verdict says the reviewed commit was missing |
| Left the history | the commit exists, `git merge-base --is-ancestor` fails, as after a rebase or a history rewrite | full first review; `## Unreviewed commits` says `<stamp>` left the history and lists the whole branch, `git log --format='%h %s' <BASE_REF>..<REVIEWED>`, as unreviewed |
| Verdict missing | the previous verdict file is gone and the stamp came from elsewhere | full first review; the verdict names the verdict file as missing |

- Why: a stamp outside the branch's ancestry has no range to diff, so trusting it would review the wrong thing.

- A hand push after the stamp is usable; a history rewrite shows up as one of the two non-usable rows.

- Every full first review from this table still skips each finding already posted as a PR comment, and the verdict says which input was missing.
  - Why: the posted comments stay on the PR whatever happened to the commit or the verdict file, so raising them again duplicates them.

## 2. Nothing to review

When `<REVIEWED>` equals the stamp, there is no pending write, and the available intent is unchanged, run no code leg and post no second guide. Print `head <short SHA> already reviewed` only if there is no new Important context finding. A pending write is a description refresh or a finding post the previous verdict lists as pending.

- Check both prior verdicts for pending writes if the latest verdict covered intent only. Reconcile
  them with posted receipts before retrying a write.

- Compare the available PR title and description's `## Context` section with the `Intent:` digest in the saved stamp. Use `shasum -a 256` on the same inputs as the stamped run.
  - A confirmed difference means the run's goal changed, so run a full review at `<REVIEWED>`, the same commit.

  - When those inputs are unavailable or there is no open PR, skip the digest comparison. A source retrieval error alone is insufficient evidence of an intent change.

- If the code legs can be skipped but a new Important context finding remains, include it in the
  verdict and report. Use the normal duplicate checks when reviewing a colleague's PR.

  - Compare the finding's fingerprint with `Intent context: <digest>` from the prior complete verdict.
    Compute SHA-256 of compact ASCII JSON with no trailing line break, shaped as
    `[missing_need, [[role, ref], ...]]`. Use a Boolean for `missing_need`. Sort and deduplicate the
    role and source ID pairs. Leave out error text so changing timeout messages do not create findings.

  - A missing or different prior fingerprint makes the finding new. When it matches, keep the finding
    in the prior verdict and follow the pending-write rules. A fingerprint change calls for context
    reporting. A confirmed intent content change still calls for a full code review.

## 3. The new diff

The new diff is what `git log -p --cc --reverse <stamp>..<REVIEWED> --not <BASE_REF>` prints, written to `<RUN_DIR>/rereview.diff`.

- Why: `--not <BASE_REF>` drops the commits a base-branch merge brought in.
  - `--cc` shows a merge commit as its conflict-resolution edits alone.

  - So the diff holds the fix commits' changes and the conflict edits, never the base branch's own changes.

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

- Run a fourth, or fortieth, re-review like the first: no round cap stops it or asks the developer to step back.
  - Why: each re-review is bounded by its own new diff, so a count of rounds measures nothing.
