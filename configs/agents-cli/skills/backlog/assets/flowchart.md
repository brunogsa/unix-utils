---
words-budget: off
lines-budget: off
---

# Backlog flow overview

The backlog workflow turns a notes file into ranked backlog tasks and removes each note only after the user accepts it. The [backlog skill](../SKILL.md) defines the workflow, and its numbered steps take precedence over this page.

Numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **Source block** is the `text` fence under a task's `**Source notes**:` line. Only the helper script writes into it, so notes stay byte for byte.

- **`absorb`** copies one whole paragraph into each target task's source block, re-reads the backlog, then deletes the paragraph from the notes file.

- **`check`** lists every backup paragraph found neither in the notes file nor in a source block. Exit 0 means nothing was lost. Its last line is a progress bar.

- **`note`** appends one raw idea to the inbox, one blank line after the previous note.

- **Inbox** is `configs/agents-cli/backlog-notes.txt`, the committed default notes file.

- **Round** is one batch of up to 4 notes, each with its own question.

## Flowchart

```mermaid
flowchart TD
  n0(["0. Run /backlog note with one idea"]):::start
  n0 --> n0a(["0a. Append it verbatim to the inbox and compare the printed text"])
  n1(["1. Run /backlog with optional notes file and backlog path"]):::start
  n1 --> n2["2. Step 1 · Copy the notes to a dated backup next to them"]:::state
  n2 --> n3["3. Step 2 · Cluster kept paragraphs into ranked tasks with empty source blocks"]:::state
  n3 --> n4{"4. Step 3 · Any paragraph left that absorb has not refused?"}
  n4 -->|"Yes"| n4a["4a. Show the check progress bar, then print up to 4 full paragraphs with task details"]
  n4a --> n4b["4b. Ask one question per note, offering a recommended Accept or Discard and one concrete alternative"]:::skill
  n4b --> n4c["4c. Absorb accepted notes bottom-up and compare each printed text with the accepted note"]:::state
  n4c --> n4d["4d. Update each corrected task and queue its note again. Delete each discarded paragraph whole"]:::state
  n4d --> n4
  n4 -->|"No"| n5["5. Step 4 · Move whole entries for rank changes and renumber"]:::state
  n5 --> n6{"6. Check against this run's backup finds nothing missing except discarded notes?"}:::gate
  n6 -->|"No"| n6a(["6a. Stop before committing, show the missing paragraphs and ask the user how to restore them"])
  n6 -->|"Yes"| n6b["6b. Show paragraphs a confirmed interrupted run's backup reports and wait for the user's answers"]:::gate
  n6b --> n7["7. Commit the backlog once, with tracked notes"]:::state
  n7 --> n8(["8. Report the task count, backup path, refused and discarded notes, leaving deletions to the user"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The pseudo-code shows what the agent running the skill does. It does not run.

```python
INBOX = "configs/agents-cli/backlog-notes.txt"


# 0 · /backlog note IDEA
def backlog_note(idea):
    printed = run("note", INBOX, stdin=idea)              # 0a · no commit
    if printed != idea:
        return tell_user(idea, printed)


# 1 · /backlog [NOTES] [--file BACKLOG]
def backlog(notes=INBOX, backlog_file="configs/agents-cli/BACKLOG.md"):
    if is_empty(notes):
        return                                            # nothing to digest, no backup
    backup = copy_to_dated_backup(notes)                  # 2 · keep any older backup
    older = [b for b in older_backups(notes)              # ask only when check
             if run("check", b, backlog_file, notes).missing  # reports a gap
             and user_confirms_interrupted(b)]
    cluster_and_rank(notes, backlog_file)                 # 3 · source blocks stay empty
    discarded = []
    while has_unrefused_paragraphs(notes):                # 4 · refused notes stay
        progress, missing = run("check", backup, backlog_file, notes)  # 4a ·
        if set(missing) - set(discarded):
            return stop_and_ask_how_to_restore(missing)   # 6a · nothing committed
        print(progress)
        batch = pick_up_to_four(read_numbered(notes))     # 4a ·
        answers = ask_one_question_per_note(batch)        # 4b ·
        for note in sorted(accepted(answers), key=last_line, reverse=True):
            moved = run("absorb", notes, backlog_file, note.lines, note.tasks)  # 4c ·
            if moved != note.accepted:
                return stop_and_tell_user(note, moved)
        for note in corrected(answers):
            update_task(note)                             # 4d · asked again next round
        for note in discards(answers):
            delete_whole_paragraph(notes, note)           # 4d · no task, no absorb
            discarded.append(note.paragraph)
    move_entries_for_rank_changes(backlog_file)           # 5 ·
    missing = run("check", backup, backlog_file, notes)
    if set(missing) - set(discarded):                     # 6 ·
        return stop_and_ask_how_to_restore(missing)       # 6a · nothing committed
    reported = [p for b in older for p in run("check", b, backlog_file, notes)]
    show_and_wait_for_answers(reported)                   # 6b · may be imported
    commit_once(backlog_file, notes if tracked(notes) else None)  # 7 ·
    return report(task_count(backlog_file), backup, refused(notes), discarded)  # 8 ·
```
