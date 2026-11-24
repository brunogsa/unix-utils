# Re-review: review only what changed since the stamp

Read this from §3, right after `<REVIEWED>` is recorded. It decides whether the run is a full review or a re-review, and what a re-review changes in §3 to §6.2. A re-review is the same command as a first review: `/quality-gate` on the branch again, or `/pr-review <pr-url>` again, with no new flag.

## 1. Find the stamp and classify it

The stamp is a `Reviewed commit: <sha>` line. Take it from the first source that has one:

- On the developer's own branch with an open PR, the description's `## Unreviewed commits` section.

- The newest complete verdict for this branch in CWD. A complete verdict has the stamp line and a `## Unreviewed commits` section, because §6.2 writes that section last, through `write-atomically.py`.
  - A verdict without that section was cut short by a crash: ignore it, so the run re-reviews from the stamp the last complete run left.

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

When `<REVIEWED>` equals the stamp, no write is pending, and the intent sources are unchanged, run no leg, post no second guide, and print `head <short SHA> already reviewed`. A pending write is a description refresh or a finding post the previous verdict lists as pending.

- Re-read the intent sources first: the PR title and the description's `## Context` section.
  - Compare their `shasum -a 256` digest with the `Intent:` line the stamped run wrote into its `stamp.md`.

  - A difference means the run's goal changed, so run a full review at `<REVIEWED>`, the same commit.

  - With no open PR there are no such sources, and the digest check is skipped.

## 3. The new diff

The new diff is what `git log -p --cc --reverse <stamp>..<REVIEWED> --not <BASE_REF>` prints, written to `<RUN_DIR>/rereview.diff`.

- Why: `--not <BASE_REF>` drops the commits a base-branch merge brought in.
  - `--cc` shows a merge commit as its conflict-resolution edits alone.

  - So the diff holds the fix commits' changes and the conflict edits, never the base branch's own changes.

- A `rereview.diff` with no `diff --` line means only base merges landed since the stamp.
  - Run no leg, and write the verdict saying the new diff is empty.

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

- Raise none of the findings the previous complete verdict lists, nor any posted as a PR comment, as a new finding.
  - Give the merge agent the previous verdict's path and the posted comments' bodies, and tell it to match by defect, never by line or wording.

  - A finding whose defect is still present at `<REVIEWED>` is reported once as `not fixed`, naming the earlier finding; that is not a repeat.

  - A finding the previous verdict records as posted counts as reported even when its comment was deleted.

- Run a fourth, or fortieth, re-review like the first: no round cap stops it or asks the developer to step back.
  - Why: each re-review is bounded by its own new diff, so a count of rounds measures nothing.
