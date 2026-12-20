# CI outcome block

Reproduce this layout exactly when the watch stops.

```markdown
## CI outcome

Stop reason: <all green | no PR left to fix | no PR left to watch | CI pass not verified | window ended>

### PRs
- <PR URL>: <green | no checks | all checks skipped | no successful checks | red: <reason from the closed list> | merged | closed>
  - Human merge requirements: <confirmed approvals, draft status, or resolution tasks>
  - Open review threads: <count, auto-solve off only>

### Fixes
- <SHA>: <base update, review thread fix or fixed check name>, layer <layer>, propagated to <layers>, fix PR <URL or none>

### Review threads
- Answered, awaiting human resolution: <thread link and latest signed reply>
- Outstanding trusted thread: <thread link and reason, including held or failed replies>
- Excluded thread: <thread link and reason>

### Fix-commit review
<result of the diff-only review of the watch's fix commits; each open Important finding with the SHA it reviewed>

### Time
- Poll-wait minutes: <n>
- Working minutes: <n>
```

Write "none" under a section with no entries.
