# Prepare the pinned PR snapshot

## Pin the pull request

- Resolve `owner/repo` and the positive PR number from the GitHub PR URL.

- Read `gh api repos/<owner>/<repo>/pulls/<n>` into `pr.json` and [check its state](github-guards.md#guard-the-snapshot).

- Pin its full `.head.sha` and `.base.sha`, base and head branches, and base repo's default branch from this response.

- Create a fresh private run directory under `/tmp/pr-review-<owner>-<repo>-<n>/` so overlapping runs have separate clones. Keep earlier work directories for re-review and diagnostics.

- Clone the base repo to `<work dir>/repo` with `--no-checkout --template= --no-recurse-submodules`.

- Suppress system and global configuration for Git operations in the clone with `GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null`.

- Set the clone's `core.hooksPath=/dev/null` and `core.fsmonitor=false` during clone so consumers inherit them.

- Invoke Git and gh from the trusted harness with program names resolved outside the clone.

- Use the authenticated gh Git credential helper if the repository requires it.

- Fetch `refs/pull/<n>/head` and `refs/heads/<base branch>` into separate named refs with `--no-recurse-submodules`.

- Verify that both refs equal the pinned head and base SHAs.

- Compute their merge base.

- Stop with the expected and actual SHAs if either ref moved or the merge base is unavailable.

- Create local branch `pr-<n>` at the full pinned head with hooks disabled.

- Read checkout source as data.

- Save the full patch as `diff.patch` using the shared review diff options:

  ```bash
  git diff --no-ext-diff --no-textconv --no-color --submodule=short \
    --src-prefix=a/ --dst-prefix=b/ -M -U20 <merge-base> <head> --
  ```

- Run the trusted `review-common/scripts/extract-commentable-lines.sh` and `extract-skipped-files.sh` on that patch.

- The full gate and guide reuse it.

- An incremental gate gets a separate patch for its narrower range.

- Save `snapshot.json` with `repository`, `number`, `url`, `head_sha`, `base_sha`, `merge_base`, `base_ref`, `head_ref`, and `default_branch`.

- Include absolute paths for `clone`, `diff` and `pr_metadata` (the saved `pr.json`).

- Persist the artifact.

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

  Pass the result to quality-gate and the guide as prepared CI evidence. If selected for baseline comparison, collect the merge base's published CI once into a separate file with its own SHA. A missing baseline supplies no pre-existing attribution. Neither artifact authorizes local execution.

- Rate the whole PR with [review-risk](../../review-risk/SKILL.md) from the pinned full patch and write its receipt to `<work dir>/risk-tier_pr-<n>.md`.

- Both downstream skills consume this receipt.

- Keep the PR's base commit distinct from the merge base used for its full patch.
