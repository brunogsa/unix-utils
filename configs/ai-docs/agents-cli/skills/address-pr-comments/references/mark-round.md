
### Pause for marks (main, without `--auto`)

Post one chat message naming the verdict file and its finding count, then stop: no cluster, commit, push or reply yet.

- The developer writes marks in that file (`../address-verdicts/references/mark-grammar.md`) and says the marks are in; that message approves every commit, push and reply, with no further prompt.
  - Why: the developer decides which findings act, and only after marking them.

- A session that dies during the pause loses nothing: a re-run finds the same file (`references/fetch-cluster-propose.md` 3h), keeps its marks and pauses again.

- Under `--auto` there is no pause: the judge marks the findings.

### Marks pass

Once the marks are in, dispatch the same agent in the background:

```
Read ~/.claude/skills/address-pr-comments/references/fetch-cluster-propose.md
and cluster-and-propose.md in the same folder, and execute 3a-3g, skipping 3h,
for PR <n> in <OWNER_REPO> with the same
ME and filters, reading the developer's marks from the verdict file <path>
and nothing else for marks.

Return ONLY the proposal block - never the raw fetched JSON.
```

Under `--auto` the cluster pass in `references/auto-solve-judge.md` runs 3f-3g in place of this dispatch.
