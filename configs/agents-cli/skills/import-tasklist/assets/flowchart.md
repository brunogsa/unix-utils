---
words-budget: off
lines-budget: off
---

# Import tasklist flow overview

Restore selected backlog entries and their dependencies to the live tasklist. The [owning skill](../SKILL.md) defines the workflow.

## Glossary

- **Background dispatch** starts the sweeper after you try to import every selected entry. You can report results before cleanup finishes.

- **`Depends on`** stores exact task titles. A title must match exactly one live task before you can link it as a dependency.

- **`--file <path>`** selects the backlog file. The default is `tasklist.md` in the working directory.

- **Local ID** selects a backlog entry by its leading number. With no IDs, every entry is selected.

- **`pending` and `in_progress`** are task statuses. Absent or unrecognized values import as pending.

- **Returned ID** identifies the new task. Adding this ID to the subject gives you a folded subject. You can then group IDs by title to restore dependencies.

- **Tasklist sweeper** removes successful imports, deletes duplicates and renumbers the remaining entries.

## Flowchart

### Overall flow

~~~mermaid
flowchart TD
  recreate["Recreate selected entries"]:::start
  restore["Restore dependencies and queue cleanup"]
  empty(["Report nothing imported"])
  result(["Report import and dependency outcomes"])

  recreate -->|"Missing or empty file, or no matching entries"| empty
  recreate -->|"Attempted selected entries"| restore
  restore --> result

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Recreate selected entries

~~~mermaid
flowchart TD
  n1(["1. Invoke import-tasklist"]):::start --> n2{"2. Step 1 · Backlog file exists and is nonempty?"}
  n2 -->|"No"| n2a(["2a. Report nothing to import"])
  n2 -->|"Yes"| n3["3. Step 2 · Read entries and select by local ID"]
  n3 --> n4{"4. Any entries selected?"}
  n4 -->|"No"| n4a(["4a. Report unresolved IDs and stop"])
  n4 -->|"Yes"| n5{"5. Any selected entry still to attempt?"}
  n5 -->|"Yes"| n5a["5a. Step 3 · Extract status, dependency titles, and verbatim description"]
  n5a --> n5b["5b. Step 4 · Create task with the backlog subject and description"]:::state
  n5b -->|"Task created"| n5c["5c. Step 5 · Fold returned ID into subject and set recognized status"]:::state
  n5b -->|"Creation failed"| n5d["5d. Step 6 · Record the failed entry and retain it"]
  n5c -->|"Update failed"| n5d
  n5c -->|"Update succeeded"| n5e["5e. Step 6 · Record successful local ID for linking and removal"]
  n5d --> n5
  n5e --> n5
  n5 -->|"No"| n6(["6. Proceed to dependency restoration"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Restore dependencies and queue cleanup

~~~mermaid
flowchart TD
  n7["7. Step 7a · Read the live tasklist once and index folded subjects by title"]
  n7 --> n8{"8. More dependency titles for successful imports?"}
  n8 -->|"Yes"| n8a{"8a. Steps 7b and 7c · Exactly one task matches the title?"}
  n8a -->|"Yes"| n8a1["8a1. Attach the matching task ID as a dependency"]:::state
  n8a -->|"No"| n8a2["8a2. Record missing or ambiguous title and any matching IDs"]
  n8a1 --> n8
  n8a2 --> n8
  n8 -->|"No"| n9["9. Step 8 · Dispatch tasklist-sweeper · agent-pinned · background · serial"]:::dispatch
  n9 --> n10(["10. Report imports, failures, statuses, and unresolved dependencies"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names describe what the agent running the import does. Numbered comments match the steps in the flowchart.

~~~python
def import_tasklist(local_ids, file="tasklist.md"):               # 1 ·
    if missing_or_empty(file):                                  # 2 · Step 1
        return report_nothing_to_import()                       # 2a ·
    entries, unresolved_ids = split_and_select(file, local_ids) # 3 · Step 2
    if not entries:                                             # 4 ·
        return report_empty_selection(unresolved_ids)           # 4a ·

    tracked = []
    for entry in entries:                                       # 5 ·
        # 5a · Step 3 · Split titles on "; " and strip one trailing blank separator.
        status, titles, description = extract_fields(entry)
        created = task_add(entry.subject, description)           # 5b · Step 4
        updated = None
        if created.success:
            # 5c · Step 5 · Leave unrecognized statuses pending and report them.
            updated = fold_subject_and_set_status(created.id, entry, status)
        if not created.success or not updated.success:
            # 5d · Step 6 · A failed fold leaves an unfolded task and the original entry.
            record_import_failure(entry, created, updated)
            continue
        tracked.append((entry, created.id, titles))               # 5e · Step 6

    restore_dependencies_and_queue_cleanup(file, tracked)        # 6 ·
    return report_import(tracked, entries, unresolved_ids)       # 10 ·


def restore_dependencies_and_queue_cleanup(file, tracked):
    tasks = index_folded_subjects_by_title(task_list())           # 7 · Step 7a
    for entry, task_id, titles in tracked:
        for title in titles:                                    # 8 ·
            matches = tasks.get(title, [])
            if len(matches) == 1:                               # 8a · Steps 7b and 7c
                attach_dependency(task_id, matches[0])           # 8a1 ·
            else:
                record_unresolved_title(entry, title, matches)  # 8a2 ·
    # 9 · Step 8 · Dispatch once with the absolute path and only successful local IDs.
    dispatch_sweeper(absolute_path(file), local_ids_of(tracked))
~~~
