---
name: session-work
description: "Use when recording tasklists, classifying discoveries, writing scratchpad notes, or dispatching and verifying agent work."
---

# Session work

Accept the caller's prepared session context and requested job. Use the matching workflow and return its result to the caller.

| Job | Result and writes |
|---|---|
| Track tasks | Use [tasklists](references/tasklists.md) to record task state and return task identifiers. |
| Classify a discovery | Use [scouts](references/scouts.md) to classify the finding and record it at its destination. |
| Keep working notes | Use [notes](references/notes.md) to persist the supplied context and return the scratchpad path. |
| Dispatch or verify work | Use [dispatch](references/dispatch.md) to select a worker or check the supplied result and return the evidence. |
