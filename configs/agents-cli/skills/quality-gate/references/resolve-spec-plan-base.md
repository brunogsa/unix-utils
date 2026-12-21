# Resolve the spec, the plan and the base ref

Use these selection rules and error messages during §1 and §2, before dispatch.

## Spec and plan

An explicit `--spec` or `--plan` accepts any readable Markdown file. Positional paths use their `spec_` or `plan_` prefix to identify the kind.

- Reject duplicate selections for the same kind, including a flag and a positional argument. Name the kind and both selections in the error.

- Reject a missing, unreadable, or invalid explicit file during argument validation. Name the path and the expected kind. A flag value of `none` explicitly leaves that kind absent and skips discovery.

- If a search finds multiple matches, list the candidate paths in one prompt, grouped by kind. Let the user pick one path or choose to run without that kind.

- With `--auto`, list the same candidates in the error and tell the caller to pass `--spec <path|none>`, `--plan <path|none>`, or both as applicable.

## Base ref

Use the first applicable message and stop. Substitute the actual ref in the messages.

- Outside a Git worktree, say `Quality gate requires a Git worktree. Run it from the branch to review, or run /metrics-review for metrics alone.`

- With no committed HEAD, say `Quality gate requires a committed HEAD. Run it from a branch with commits to review.`

- If automatic detection fails, say `Could not detect a review base from origin/HEAD, local main, or local master. Retry with --base-ref <ref>.`

- If the chosen base fails commit validation, say `Review base <ref> does not resolve to a commit. Retry with --base-ref <ref>.`

- If the chosen base has no common ancestor with HEAD, say `No common ancestor found for HEAD and <ref>. Fetch missing history or retry with --base-ref <ref>.`
