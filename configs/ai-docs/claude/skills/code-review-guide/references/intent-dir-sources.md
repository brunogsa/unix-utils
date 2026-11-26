# Business-goal sources from `--intent-dir`

Read the `.md` files in the given dir as the sources, except `broken-refs.md`, and call no tracker.

- `broken-refs.md` holds a finding body for the PR's author, not intent.

- List ticket, project and epic files first, then the PR's.

- An empty or missing dir stops the guide with an error naming the dir's path.
