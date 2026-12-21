# Comment gate - the pre-commit check on new comments

Read this when either coder (§4.0) adds a code comment or docstring in a commit.

Each coder, `tdd-green-coder` or `direct-coder`, dispatches `comment-gatekeeper` on its staged diff before every commit that adds a comment, per [commit-standards](../../commit-standards/SKILL.md).

- On `BLOCK`, the coder applies the code change the verdict names for each quoted comment (a rename, an extracted named function, a typed constant), then re-runs the gate before committing.

- On `ALLOW`, the coder commits. The verdict names the keep-list kind for each new comment.

- The orchestrator dispatches nothing here. If the coder could not run the gate, treat its report as `blocked` under §5.2. Never count it as a pass.
