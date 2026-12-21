# `<parent>` argument - stacked-PR resolution

Read this only if the caller supplied a `<parent>` PR number or branch. Step 1 uses it to resolve the base, scope the digest and inform the writer.

- A PR number resolves via `gh pr view <n> --json headRefName`; a branch name is used as-is.
- Use the parent's head branch verbatim as the branch to fetch and as the
  GitHub base branch.
- Use its full `refs/remotes/origin/<parent-branch>` ref for the changes digest
  so it scopes to this PR's own delta even when a local branch has the same name.
- Only an explicit argument creates a stack. Never infer one from plan entries, branch ancestry or open PRs.
- Pass the parent to the step 2 agent. Include `Stacks on #<parent>` in `## Jira link` so reviewers can see the dependency on the page.
  - That section budgets 4 lines for ticket and related-PR links, which is where the stack pointer belongs and where it has room.
  - Above the first heading it would have no budget at all, so it never goes there.

Chain workflow (propagation, merge order, post-merge sync) belongs to `implement`'s `references/stacked-prs.md`, never to this skill.
