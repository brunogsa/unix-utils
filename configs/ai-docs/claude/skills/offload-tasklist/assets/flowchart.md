# offload-tasklist - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the numbered steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

Two renderings of the same flow, kept cross-checkable on purpose. The `# N` comments in the pseudo-code are the diagram's node ids, so an id with no matching comment is drift.

## Pseudo-code

Python-shaped for readability only; nothing here runs, and the function names stand for steps this skill performs, not real APIs.

```python
# 1 · Entry: /offload-tasklist [--file <path>] [id...]
def offload_tasklist(ids, file="tasklist.md"):  # file defaults to tasklist.md in CWD
    # 2 · Step 1 - no args = every pending task (in_progress left
    #     alone); named ids = exactly those, drawn from pending or
    #     in_progress. A named id that doesn't resolve is excluded here.
    selected = apply_scope_rule(task_list(), ids)
    if not selected:                                        # 3
        return stop("nothing offloaded")                    # 3a · no file write, no sweeper

    # 4 · Step 2 - tasklist read each selected task for its description
    #     and "Blocked by: #<id>[, #<id>...]" line; keep this
    #     tasklist snapshot on hand to resolve blocker ids to titles.
    entries = [task_get(t) for t in selected]

    # 5 · Step 3 - Write the batch to a scratchpad file, then append it
    #     with `cat <scratch> >> <tasklist file>`; never Write/Edit
    #     the tasklist file (Write would clobber entries this skill never
    #     read) and never type entries into a heredoc (guard blocks it).
    #     A Status line is written only for an in_progress task
    #     (absent means pending). Depends-on titles resolve from each
    #     Blocked-by id against the Step-1 snapshot; provisional
    #     local ids start at 1.
    exit_code = append_entries(file, entries)
    if exit_code != 0:                                      # 6
        return stop("append failed")                        # 6a · no tasklist_update, no sweeper

    # 7 · Step 4 - delete every appended task now that its entry landed.
    results = [task_update(t.id, status="deleted") for t in selected]

    # 8 · Step 5 - inspect success on every result; watching only
    #     for a thrown error would miss a well-formed delete that
    #     still failed.
    failures = [r for r in results if not r.success]

    # 9 · Step 6 - spawn regardless of whether every delete succeeded.
    dispatch("tasklist-sweeper", background=True, file=abspath(file))

    return report(len(selected), failures)
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. /offload-tasklist [--file &lt;path&gt;] [id...]"]):::start
  n2["2. Step 1 · tasklist to enumerate candidates;<br/>apply scope rule (no args = every pending;<br/>named ids = pending/in_progress only)"]
  n3{"3. Selection empty?"}
  n3a(["3a. Report nothing offloaded; stop -<br/>no file write, no sweeper spawn"])
  n4["4. Step 2 · tasklist read each selected task<br/>(description + Blocked-by list);<br/>keep Step 1's tasklist output on hand"]
  n5["5. Step 3 · Append one entry per task to<br/>the tasklist file - Write the batch to a scratchpad file,<br/>then Bash cat scratch &gt;&gt; the tasklist file (never Write/Edit it, never a heredoc):<br/>header, Status (only if in_progress), Depends-on resolved from blockers,<br/>Description, one trailing blank-line separator"]:::state
  n6{"6. Append exited 0?"}
  n6a(["6a. Report write failure; stop -<br/>no tasklist_update calls, no sweeper spawn"])
  n7["7. Step 4 · tasklist_update status=deleted<br/>for each appended task"]
  n8["8. Step 5 · Inspect every tasklist_update<br/>result's success field"]
  n9["9. Step 6 · Dispatch tasklist-sweeper<br/>(agent-pinned · background),<br/>naming the tasklist file's absolute path"]:::dispatch

  n1 --> n2 --> n3
  n3 -->|"yes"| n3a
  n3 -->|"no"| n4 --> n5 --> n6
  n6 -->|"no"| n6a
  n6 -->|"yes"| n7 --> n8 --> n9

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```
