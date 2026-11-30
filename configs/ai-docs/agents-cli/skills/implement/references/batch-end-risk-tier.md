# Batch-end - rate the tier first

Read this from [`batch-end-pr.md`](batch-end-pr.md), before the `pr-creator` dispatch.

Rate the branch's risk tier once with the `review-risk` skill, over the whole branch diff against §1.2's base.

- Store the rating with its `write` mode in `risk-tier_<branch-slug>.md` in CWD, with `git rev-parse HEAD` as the full SHA.
  - A missing, failed or out-of-range rating is stored as High.

  - Why: the consumers read this one file, so none of them rates again and they cannot disagree.

- Pass `--risk-tier-file <that path>` in the `pr-creator` dispatch prompt and to `code-review-guide`.

- §8.2's `/quality-gate` invocation and §8.4's refresh pass the same file by the same flag.
  - Why: a refresh after fix commits runs `check` with the new SHA, so the rating is redone only when the stored one no longer matches.
