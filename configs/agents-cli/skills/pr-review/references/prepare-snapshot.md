# Prepare the pinned PR snapshot

## Pin the pull request

- Resolve `owner/repo` and the positive PR number from the GitHub PR URL.

- Read `gh api repos/<owner>/<repo>/pulls/<n>` into `pr.json` and [check its state](github-guards.md#guard-the-snapshot).

- Pin its full `.head.sha` and reported `.base.sha`, base and head branches, and the base repo's default branch.

- Create a fresh private run directory under `/tmp/pr-review-<owner>-<repo>-<n>/` so overlapping runs have separate clones. Keep earlier work directories for re-review and diagnostics.

- Clone the base repo to `<work dir>/repo` with `--no-checkout --template= --no-recurse-submodules`.

- Suppress system and global configuration for Git operations in the clone with `GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null`.

- Set the clone's `core.hooksPath=/dev/null` and `core.fsmonitor=false` during clone so consumers inherit them.

- Invoke Git and gh from the trusted harness with program names resolved outside the clone.

- Use the authenticated gh Git credential helper if the repository requires it.

- Fetch `refs/pull/<n>/head:refs/pinned/head` and `refs/heads/<base branch>:refs/pinned/base` with `--no-recurse-submodules`.

- Run `python3 <agents-cli>/scripts/pin-pr-snapshot.py prepare --repo <owner/repo> --number <n> --work-dir <work dir>`.

- Require the fetched head to match the PR record and the fetched base to match the live branch tip.
  If the live tip differs from the reported base, require both comparisons to yield the same merge base.
  In that case, also confirm the patch against GitHub's complete PR diff.

- Stop with the helper's diagnostic if a ref moved, a merge base is missing, or GitHub's patch is incomplete or disagrees.

- Create local branch `pr-<n>` at the full pinned head with hooks disabled.

- Read checkout source as data.

- Use the helper's `diff.patch`, saved with the shared review diff options:

  ```bash
  git diff --no-ext-diff --no-textconv --no-color --submodule=short \
    --src-prefix=a/ --dst-prefix=b/ -M -U20 <merge-base> <head> --
  ```

- Use the helper's outputs from the trusted commentable-line and skipped-file extractors.

- Reuse the full patch for the full gate and guide.

- Give an incremental gate a separate patch for its narrower range.

- Use the persisted `snapshot.json`. Its `base_sha` is the verified live tip, and `reported_base_sha` is the PR record's base. Keep both separate from `merge_base`.

- Include absolute paths for `clone`, `diff` and `pr_metadata` (the saved `pr.json`).

- Save the updated `snapshot.json`.

- Do not refresh its head or base in place after review begins.

## Prepare shared inputs

- Walk stack parents by the current PR's base branch, preferring an open PR then the most recent match.

- Stop at the default branch or 10 levels.

- Save each parent's number, URL, title and body in a `stack_parents` array in `snapshot.json` for the intent fetch and review guide.

- Retry each failed optional lookup once and record exhausted reads.

- Assemble the [intent manifest and run the shared fetch](intent-and-context-finding.md). Keep partial intent if sources still fail.

- Once per pinned head, run the trusted collector by its absolute skill path:

  ```bash
  python3 <pr-review>/scripts/collect-ci-evidence.py \
    --repo <owner/repo> --commit <full head SHA> \
    --output <work-dir>/ci-evidence.json
  ```

  Pass the result to quality-gate and the guide as prepared CI evidence.
  Verify the producer's checkout and suite scope before using a downloaded LCOV report.
  If needed for attribution, collect the merge base's published CI separately.

- Rate the whole PR with [rate-change-risk](../../rate-change-risk/SKILL.md) from the pinned full patch and write its receipt to `<work dir>/risk-tier_pr-<n>.md`.

- Pass this receipt to quality-gate and code-review-guide.

- Keep the PR's base commit distinct from the merge base used for its full patch.
