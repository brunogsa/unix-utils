# `<parent>` argument - stacked-PR resolution

Read this only if the caller supplied a `<parent>` PR number or branch. Step 1 uses it to choose the base, limit the digest and inform the writer.

- For a PR number, run `gh pr view <n> --json headRefName`. For a branch name, use it as given.
- Fetch the parent's head branch and use its exact name as the GitHub base branch.
- Use the full `refs/remotes/origin/<parent-branch>` ref for the changes digest. This limits the digest to this PR’s changes even if a local branch has the same name.

- Only an explicit argument creates a stack. Never infer one from plan entries, branch ancestry or open PRs.
- Pass the parent to the step 2 agent. Include `Stacks on #<parent>` in `## Jira link` so reviewers can see the dependency on the page.
  - That section reserves 4 lines for ticket and related-PR links, including the link to the parent.
  - Never put that link above the first heading. The budget allows no lines there.

- Leave propagation across the stack, merge order and post-merge sync to `implement`'s `references/stacked-prs.md`. Never handle those steps here.
