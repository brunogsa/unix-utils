# CI outcome block

Reproduce this layout exactly when the watch stops.

```markdown
## CI outcome

Stop reason: <all green | no PR left to fix | no PR left to watch | window ended>

### PRs
- <PR URL>: <green | all checks skipped | red: <reason from the closed list> | merged | closed>
  - Open review threads: <count, auto-solve off only>

### Fixes
- <SHA>: fixed <check name>, layer <layer>, propagated to <layers>, fix PR <URL or none>

### Threads addressed
- <thread link>: <how it was addressed>

### Fix-commit review
<result of the diff-only review of the watch's fix commits; each open Important finding with the SHA it reviewed>

### Time
- Poll-wait minutes: <n>
- Working minutes: <n>
```

Write "none" under a section with no entries.
