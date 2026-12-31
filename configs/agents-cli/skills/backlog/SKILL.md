---
name: backlog
description: "Use for /backlog [NOTES] or /backlog note IDEA. Moves notes, by default the backlog-notes.txt inbox, verbatim into ranked BACKLOG.md tasks after the user accepts each one. note appends a raw idea to the inbox. Writes a backup, then commits."
disable-model-invocation: true
---

# Backlog

Turn a notes file into ranked [backlog entries](../../formats/backlog.md) without losing a line. Each paragraph leaves the notes file only after the user accepts how a task absorbed it.

## Usage

```
/backlog [NOTES] [--file BACKLOG]
/backlog note IDEA
```

- `NOTES` is the notes file. Resolve relative paths from the current working directory. It defaults to the inbox, `configs/agents-cli/backlog-notes.txt` in the unix-utils checkout (`~/unix-utils`).

- `BACKLOG` defaults to `configs/agents-cli/BACKLOG.md` in the same checkout.

- `note IDEA` only [captures an idea](#capture-an-idea) for a later run. It creates no task.

There is no `--auto` mode, because every deletion from NOTES needs the user's acceptance.

The helper is `python3 -I <this skill's directory>/scripts/capture-backlog-notes.py` ([script](scripts/capture-backlog-notes.py), [tests](scripts/tests/)). Run it with `--help` for its exact contract.

- `absorb NOTES BACKLOG --lines A[-B] --task TITLE [--task TITLE ...]` copies one whole paragraph into each named task's source block.

  - After confirming the copies, `absorb` deletes the paragraph from NOTES and prints the moved text. A refusal changes neither file.

  - Duplicate paragraphs in NOTES merge into one copy per task.

- `check BACKUP BACKLOG NOTES` lists every backup paragraph found neither in NOTES nor in a source block. Exit 0 means nothing is missing.

  - Its last line is a progress bar of absorbed and remaining paragraphs.

- `note INBOX` appends the idea it reads from stdin as the inbox's last paragraph, one blank line after the previous note, and prints it. A refusal leaves the inbox unchanged.

## Capture an idea

For `/backlog note IDEA`, pass the user's words unchanged through a quoted heredoc. Pick a delimiter that no line of the idea equals.

```bash
python3 -I <this skill's directory>/scripts/capture-backlog-notes.py note ~/unix-utils/configs/agents-cli/backlog-notes.txt <<'END_OF_IDEA'
IDEA
END_OF_IDEA
```

- Never shorten, fix or reword the idea. The inbox keeps raw notes.

- Compare the printed text with the user's words. Report a mismatch.

- Don't commit. The next `/backlog` run commits the emptied inbox with BACKLOG.

## Entry shape

Each task is one backlog entry. Everything after `**Description**:` belongs to the description, so `import-tasklist` carries it whole.

`import-tasklist` rewrites the file through `tasklist-sweeper`. After it runs, check `git diff` for changed source blocks.

````markdown
### 3. [Harness][Important] Integrate invariants and property-based testing

**Depends on**: Learn invariants and property-based testing

**Description**: One- or two-line summary of the work.

**Why**: The value, in the user's terms.

**Done when**: An observable outcome.

**Rank**: Why the task sits here in the execution order.

**Absorbed**: One line per source note on how this task uses it.

**Source notes**:

```text
```
````

- Pick categories and priority marks with [task-standards](../task-standards/SKILL.md). In a category that takes a priority mark, a note marked CRITICAL makes its task `[Important]`.

- Write the source block empty. Only `absorb` fills it.

## Steps

1. **Back up.** If NOTES is empty, end the run. Otherwise run `cp -n NOTES <dir>/<stem>.backup-<YYYY-MM-DD-HHMM><suffix>` next to the notes file and print the backup path.

   - The final `check` always uses this run's backup.

   - Keep every older backup of the same notes, and run `check OLD BACKLOG NOTES` on each.

   - If `check` reports missing paragraphs, ask the user whether that run stopped midway. If so, the final step also checks against it.

2. **Cluster and rank.** Read BACKLOG and the numbered notes (`cat -n NOTES`). Assign every paragraph to one or more existing or new tasks.

   - Skip a note you will recommend discarding in step 3.

   - Before proposing a new task, search BACKLOG for tasks with the same outcome. Never add a task that duplicates one.

   - Enrich an existing task when it covers the note's outcome.

   - Create a new task when no task covers the outcome, when enriching would break the task shape rules in [task-standards](../task-standards/SKILL.md), or when the work has value alone.

   - When a note points to a spec, plan or other document, copy the details the task needs into it instead of linking. task-standards requires self-contained tasks.

   - Keep related notes in the same task. Copy a note into every task it shapes.

   - Shape, split and title each task with the task shape rules. Chain the tasks split from one note with **Depends on**.

   - Check existing skills and tooling before proposing a new skill. Extend what exists, or make the need a brainstorm task.

   - When the user hasn't settled why a note matters, make it a brainstorm-why task instead of committing to a solution.

   - Treat a wish such as "would be useful" as unsettled, even with a reason attached.

   - When a note says "let's brainstorm" or "not sure", title its task as a brainstorm, not as the build.

   - When a note asks whether a practice is done right, put a research or brainstorm stage before the fix. Copy the note to any glossary task too, for the practice's entry.

   - Lead **Done when** with the outcome the user stresses most.

   - When a note proposes a broad rewrite, test it first with an eval on a sample, following the spike rules in task-standards.

   - The eval measures cost and benefit, such as suite time and bugs caught.

   - Name such an eval in the spike's title, because its experiment report is an outcome.

   - Give each destination its own task when absorbing pieces of an outside project, such as one skill or playbook per existing skill. Never bundle a whole project's pieces into one task.

   - Add new tasks in the order you would execute them, and renumber local IDs in file order.

   - Use Write only while BACKLOG is empty. Otherwise insert with Edit or `apply_patch`, so earlier source blocks are never retyped.

   - Fill every field except the source block, and give each assigned note an **Absorbed** line.

3. **Confirm, one round at a time,** until NOTES holds no paragraph except notes `absorb` refused.

   - Re-read `cat -n NOTES` so the line numbers are current.

   - Run `check BACKUP BACKLOG NOTES` and open the round with its `Progress:` line, so the user sees how many notes remain.

   - Stop and report any missing paragraph the user did not discard.

   - Pick up to 4 paragraphs, preferring notes that share a task. Before asking, print each in chat as a quote block with its line range.

   - Never shorten or paraphrase a printed note.

   - Under each note, list every target task with its ID, title, **Description** and **Done when**. Then explain how the note shapes that task, beyond its **Absorbed** line.

   - Ask one question per note with [interview-for-decisions](../interview-for-decisions/SKILL.md). Offer "Accept (Recommended)" and one concrete alternative, such as another task, a split or a new title.

   - For a note you recommend discarding, offer "Discard (Recommended)" and absorbing it into the closest task.

   - Never offer a bare "Needs change" option. The user types any other correction in the free-text answer.

   - Name the line range, task IDs, full titles and each task's change in the question and its options. The user may see only the dialog.

   - Run `absorb` for each accepted note, starting from the highest line range, so the remaining numbers stay valid. Delete the round's discarded notes only after its last `absorb`.

   - After each `absorb`, compare the text and tasks it prints with the note the user accepted. If they differ, stop and tell the user before running another `absorb`.

   - For each correction, update the task, its **Absorbed** line or its targets. Ask about that note again in the next round, and repeat until the user accepts it.

   - If the user says a note is already done, offer to discard it. Or absorb it into the closest task, marked done on its **Absorbed** line.

   - Never add a task for work another session is already doing. Recommend discarding that note.

   - When the user discards a note, add no task and drop any task drafted only for it.

   - Delete a discarded paragraph whole from NOTES with Edit or `apply_patch`, or with Write when it is all NOTES holds. Keep its text for the finish.

   - If `absorb` refuses, fix the cause it names and retry. Never move a paragraph another way.

   - A note holding a code fence or entry header line stays in NOTES. Remove its **Absorbed** lines.

4. **Finish.** Apply any rank changes by moving whole entries, then renumber.

   - Move each entry with one edit whose old text spans both positions, so the dash guard sees no new dash.

   - If a guard still blocks the move, keep the order and tell the user. Never alter a source block to pass a guard.

   - Run `check BACKUP BACKLOG NOTES` against this run's backup.

   - If `check` reports a paragraph the user did not discard in this run, stop before committing.

   - Show those paragraphs with their backup line ranges and ask the user how to restore them.

   - List each discarded paragraph in the report.

   - If the user confirmed an interrupted earlier run, also run `check` against its backup. Show the user each paragraph it reports, since `import-tasklist` may have moved it out.

   - Commit only after the user answers about every reported paragraph.

   - When `check` reports only discarded paragraphs, commit BACKLOG once, with NOTES when NOTES is tracked. Report the task count, the backup path and any refused notes left in NOTES.

   - Leave deleting the backup, and any untracked NOTES, to the user. Never delete the inbox.

## Hard rules

- Never Edit, Write or `apply_patch` the notes file or the inbox. Only `note` adds text, and only `absorb` removes it. The one exception is deleting a paragraph the user discarded.

- Never type, retype or edit a source block. Moving a whole entry is the only exception.

- Never delete a backup.

- Never add a note to a task the user has not accepted.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
