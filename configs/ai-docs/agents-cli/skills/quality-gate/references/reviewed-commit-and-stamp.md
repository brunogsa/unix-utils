# Reviewed commit and the stamp file

Read this at the start of §3 to record the reviewed commit, and in §4.1 before assembling the verdict, to write `stamp.md` and handle a failed verdict write.

## Record the reviewed commit

Record the reviewed commit now, before any leg or fix can move HEAD: `REVIEWED=$(git rev-parse HEAD)`, the full SHA. §4.1 stamps it and §6.2 reads it.
- Why: every fix commit §6 lands moves HEAD, so a SHA read later would stamp a commit the legs never saw.

- With no git, there is no commit to record: skip the stamp and §6.2.

## Write the stamp file

Write `<RUN_DIR>/stamp.md` first, as the one line `Reviewed commit: <REVIEWED>` followed by a blank line.
- The line sits above every finding, so each finding in the file was reviewed at that commit.

- Why: a finding read next to a later head must show which commit it judged.

Below the reviewed-commit line sit `Tier: <tier>` and `Runs: <N>`, per `run-count-and-flags.md` "Risk tier"; a reader of the stamp takes the commit from the `Reviewed commit:` line alone and ignores the other lines.

Read the PR description's stamp before the legs start, when an open PR exists (`gh pr view --json body`), and add the line `Unreviewed before this run: <short SHA> <subject>` to `stamp.md` for each commit `git log --format='%h %s' <description stamp>..<REVIEWED>` prints. Accept the stamp only when it is exactly 40 lowercase hex characters; any other value counts as a missing stamp.
- A full review re-reviews those commits, such as a crashed run's fix commits, and a re-review's new diff holds them.

- A stamp that is missing lists nothing; one that is not an ancestor of `<REVIEWED>` is handled by `re-review.md`, never silently overwritten.

When an open PR exists, add the line `Intent: <digest>` to `stamp.md`, the `shasum -a 256` of the PR title and the description's `## Context` section.
- Why: the next run compares it to see whether the run's goal changed since this stamp.

## A failed verdict write

When that write fails, exit non-zero and print `<RUN_DIR>/merged-findings.md` to stdout.
- Why: the findings are the run's whole product, so a CWD that rejects the verdict must not lose them or end the run with a success code.
