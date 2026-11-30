# Fetch review comments

Dispatch `agent(subAgent=general-purpose, title=Fetch PR review comments and write the verdict file, model=sonnet, effort=high)` in the background with this prompt, filling in `<n>`, `OWNER_REPO`, `ME`, and the parsed filters:

```
Read ~/.claude/skills/address-pr-comments/references/fetch-cluster-propose.md
and execute its 3a-3e and 3h yourself for PR <n> in <OWNER_REPO>, reusing the
PR's earlier verdict file as 3h says. Ignore SKILL.md's other steps - they
run in the caller's session.

ME="<ME>". Filters: by=<logins or "none">, in=<paths or "none">.

Mark each comment's is_self = (author == ME). If nothing survives the
filters, report zero matches and stop - don't write a file.

Return ONLY the verdict file's path and its finding counts (new, reused).
```

Persist the path to the run-state file. This step launches no `/improve-from-user` run: learnings reach the learning store through each finding's outcome record.
