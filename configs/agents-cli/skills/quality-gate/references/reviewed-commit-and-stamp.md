# Reviewed commit and the stamp file

Read this at the start of §3 to record the reviewed commit, and in §4.1 before assembling the verdict, to write `stamp.md` and handle a failed verdict write.

## Record the reviewed commit

Record the full SHA with `REVIEWED=$(git rev-parse HEAD)` before any leg or fix can move HEAD. §4.1 stamps it and §6.2 reads it.
- Every §6 fix commit moves HEAD. Reading the SHA later could stamp a commit the legs never reviewed.

## Write the stamp file

Write `<RUN_DIR>/stamp.md` first, starting with `Reviewed commit: <REVIEWED>` followed by a blank line.
- The line sits above every finding, so each finding in the file was reviewed at that commit.

- Why: a finding read next to a later head must show which commit it judged.

Below that line, add `Tier: <tier>` and `Runs: <N>` per "Risk tier" in `run-count-and-flags.md`. Read the commit only from `Reviewed commit:` and ignore other lines.

For an open PR, read the description's completion stamp with `pr-review-stamp.py read` before the legs start. Accept only 40 lowercase hex characters. Treat other values as missing.
For each commit `git log --format='%h %s' <description stamp>..<REVIEWED>` prints, add `Unreviewed before this run: <short SHA> <subject>` to `stamp.md`.
- A full review re-reviews those commits, such as a crashed run's fix commits, and a re-review's new diff holds them.

- A stamp that is missing lists nothing; one that is not an ancestor of `<REVIEWED>` is handled by `re-review.md`, never silently overwritten.

When the PR title and description are available, add `Intent: <digest>` to `stamp.md`. Compute `shasum -a 256` over the title and the description's `## Context` section.
If the fetch failed, carry forward the prior complete verdict's `Intent:` line when present.
- Why: the next run compares it to see whether the run's goal changed since this stamp.

Add `Intent context: <digest>` for an Important intent context finding. Compute the digest as described in [Re-review](re-review.md#2-nothing-to-review). Omit it when intent is available and sufficient.
Save the digest in the local verdict so the next run can deduplicate the finding.

Write `Review scope: intent only` when the run writes a verdict after skipping code legs on the same head or a diff containing only base merges.
The next run uses this verdict's stamp for the range and retains the latest earlier code verdict for finding history and pending posts.

## A failed verdict write

When that write fails, exit non-zero and print `<RUN_DIR>/merged-findings.md` to stdout.
- Returning the findings and a failure status preserves the review even when CWD rejects the file.
