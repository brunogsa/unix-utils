# Comment gate - the pre-commit check on new comments

Loaded when a task's commit step adds a code comment or docstring, in either lane (§4.0).

Each coder, `tdd-green-coder` or `direct-coder`, dispatches `comment-gatekeeper` on its staged diff before every commit that adds a comment, per [commit-standards](../../commit-standards/SKILL.md).

- On `BLOCK`, the coder applies the code change the verdict names for each quoted comment (a rename, an extracted named function, a typed constant), then re-runs the gate before committing.

- On `ALLOW`, the coder commits; the verdict names the keep-list kind each new comment satisfies.

- The orchestrator dispatches nothing here: it reads a gate the coder could not run as a `blocked` report under §5.2, never as a pass.
