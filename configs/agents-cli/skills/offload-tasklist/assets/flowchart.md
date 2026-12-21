---
words-budget: off
lines-budget: off
---

# Offload tasklist flow overview

Offload moves live tasks into a Markdown backlog and starts the backlog cleanup. The [offload-tasklist skill](../SKILL.md) defines the workflow.

Numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **Agent-pinned, background, serial** means run one sweeper with its configured model and continue without waiting for it.

- **Exit 0** means the append command reported success. Only then can offload remove the appended tasks from the live list.

- **`--file <path>`** selects the backlog. It defaults to `tasklist.md` in the current working directory (CWD). Resolve relative paths from that directory.

- **Live ID and local ID** identify the session task and the backlog entry, respectively. Using titles to link tasks preserves dependencies when IDs change.

- **`pending` and `in_progress`** mean queued and active. With no IDs, offload selects queued tasks. Naming IDs lets you select tasks with either status.

- **Scratchpad** is the session's local working folder, where the formatted batch is prepared before appending it.

- **`tasklist-sweeper`** removes duplicates and renumbers the backlog after new entries are added.

## Flowchart

```mermaid
flowchart TD
  n1(["1. Run /offload-tasklist with optional path and task IDs"]):::start
  n1 --> n2["2. Step 1 · Select queued tasks or eligible named tasks from the live list"]
  n2 --> n3{"3. Any eligible tasks?"}
  n3 -->|"No"| n3a(["3a. Report that no tasks were offloaded and stop"])
  n3 -->|"Yes"| n4["4. Step 2 · Read selected descriptions and blockers, keeping the live list for title lookup"]
  n4 --> n5["5. Step 3 · Format the batch in scratchpad and append it to the backlog"]:::state
  n5 --> n6{"6. Append exited 0?"}
  n6 -->|"No"| n6a(["6a. Report the write failure and stop before deleting tasks or starting cleanup"])
  n6 -->|"Yes"| n7["7. Step 4 · Delete each appended task from the live list"]:::state
  n7 --> n8["8. Step 5 · Inspect every delete result and collect failed IDs and errors"]
  n8 --> n9["9. Step 6 · Dispatch tasklist-sweeper with the absolute backlog path (agent-pinned · background · serial)"]:::dispatch
  n9 --> n10(["10. Report offloaded count, excluded IDs, and any failed deletions that left duplicates"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The pseudo-code shows what the agent running the offload does. It does not run.

```python
# 1 · /offload-tasklist [--file <path>] [id...]
def offload_tasklist(ids, file="tasklist.md"):
    # 2 · Step 1 · Keep the full live snapshot for blocker lookups.
    live_tasks = list_tasks()
    selected, excluded = select_eligible_tasks(live_tasks, ids)
    if not selected:                                      # 3 ·
        return report_nothing_offloaded()                 # 3a ·

    # 4 · Step 2 · Read each description and Blocked by list.
    details = [read_task(task.id) for task in selected]

    # 5 · Step 3 · Write the batch to scratchpad, then append it with cat.
    # Provisional local IDs start at 1. Include Status only for in_progress.
    # Resolve blockers to titles, falling back to task #ID if absent.
    # Quote same-batch title references in otherwise verbatim descriptions.
    # Leave one blank line after each description, including at EOF.
    # The backlog is append-only at this stage.
    exit_code = append_scratchpad_batch(file, details, live_tasks)
    if exit_code != 0:                                    # 6 ·
        return report_append_failed()                     # 6a ·

    # 7 · Step 4 · Delete only after the append succeeds.
    deletions = [delete_task(task.id) for task in selected]
    # 8 · Step 5 · A returned failure may carry no exception.
    failures = [result for result in deletions if not result.success]
    # 9 · Step 6 · Dispatch after a successful append even if a delete failed.
    dispatch_tasklist_sweeper(abspath(file))
    return report_offload(len(selected), excluded, failures)  # 10 ·
```
