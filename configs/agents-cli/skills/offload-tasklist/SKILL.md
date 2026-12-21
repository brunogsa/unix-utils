---
name: offload-tasklist
description: "Use for /offload-tasklist or requests to offload tasklist entries. Move unfinished tasks to tasklist.md in CWD or --file PATH. Dispatch tasklist-sweeper in the background to deduplicate and renumber."
---

# Offload Tasklist

Move unfinished tasks to a Markdown backlog file so the session tasklist holds only the work you want to keep there.

Keep the two lists separate.

- **The session tasklist**: the live task list of the running session.
- **The backlog file**: the path given with `--file`, or `tasklist.md` in CWD when none is given. A relative path resolves against CWD.

Append new entries to the backlog file. Never read the file or edit or delete existing entries.
The `tasklist-sweeper` background agent deduplicates, merges and renumbers entries after the append.

## Session tasklist operations

Use **list tasks**, **read a task** and **delete a task** on the session tasklist. `import-tasklist` also uses **create** and **update**.

- Under Claude Code, read [references/claude-code.md](references/claude-code.md) for the Task tool calls behind each operation.
- Under Codex, read [references/codex.md](references/codex.md) for the `run-tasklist.py` commands behind each operation.

## Backlog file format

`import-tasklist` and `tasklist-sweeper` use the backlog file format defined here.

Separate the header, optional Status line, optional Depends-on line and required Description line with one blank line each.

```
### <local-id>. [<category>] <title>

**Status**: in_progress

**Depends on**: <title>[; <title>...]

**Description**: <description body>
```

- **Header line**: exactly `### `, digits, `. `, then `[`. It is the only signal that a new entry starts.

  - Blank lines inside a description are not boundaries.

  - It is distinct from the single-space ` <id>. [#<returned-id>][<category>] <title>` session tasklist subject convention.

- **`<category>` and `<title>`**: what remains of a session task's subject after stripping its leading ` <id>. [#<returned-id>]`.

- **`**Status**` line**: present only for an `in_progress` task, written exactly as `**Status**: in_progress`. Absent means `pending`; never write `**Status**: pending`.

- **`**Depends on**` line**: present only when the task has one or more dependencies. Never write `**Depends on**: none`.

  - Join the blocking tasks' `<title>` values with `; `. Omit their categories.

  - [Why] Ids do not survive renumbering, and a title rarely contains a semicolon.

- **`**Description**` line**: always present. The text starts right after the label and continues verbatim and unindented across as many lines as it needs.

- **Separator**: exactly one blank line after each description, before the next header or EOF - never zero, never two.

  - Removing that one blank line restores the description byte for byte.

- **Local ids**: after a sweep they form a gapless sequence starting at 1, in file order.

  - Between an offload and its sweep, ids can repeat, because this skill writes provisional ids without reading the file.

- **Ordering**: entries keep file order; new entries are appended at the end.

## Usage

```
/offload-tasklist [--file <path>] [id...]
```

## Scope selection

- With no arguments, select every `pending` task. Leave `in_progress` tasks in place to avoid interrupting ongoing work.

- When the caller names IDs, select only those tasks with status `pending` or `in_progress`. The explicit request allows moving active work.

- If the selection is empty, report that nothing was offloaded. Stop without writing a file or starting a sweeper.

## Steps

1. List tasks to enumerate candidates, then apply the scope rule above.

   - Exclude named IDs missing from the list and tasks whose status is neither `pending` nor `in_progress`.

   - Keep this list for step 3, which uses it to look up each blocking task's title.

2. For each selected task, read the task to get its description and its blockers.

3. Append one entry per selected task to the backlog file (create the file if missing), in the format above. Never read the file first.

   Use the two steps below. Never use Write or Edit on the backlog file itself.
   Write would replace unread entries. Edit would require reading the file first, which this skill forbids.

   - Write the whole batch to a fresh file in your session scratchpad directory, e.g. `<scratchpad>/offload-batch.md`.

   - Append it with one shell call, `cat <scratchpad>/offload-batch.md >> <the backlog file>`.

   Never type entries into a shell command with a heredoc, `echo` or `printf`. The bash write guard blocks these forms because they bypass the prose-format checker.

   Offload-specific rules for filling the format:

   - Resolve each blocking id to its title from step 1's list.

   - If the list lacks a blocking ID, use `task #<id>` for that reference and keep the entry.

   - Rewrite each description reference to a same-batch session id (`#13`, `task 13`, `tasks 10 and 11`) as that task's quoted `<title>`.

   - Leave a reference to an id outside the batch as-is.

     - This is the one exception to "verbatim".

     - [Why] Session ids do not survive the sweeper's renumbering, so a kept id would point at the wrong entry.

   - Start provisional local IDs at 1 for this batch. The sweeper resolves collisions with existing entries.

4. Delete each appended task from the session tasklist only after the append command exits 0.

   - On a non-zero exit, report the write failure and leave every task in this batch in place.

5. Check each deletion result as your tool's reference describes. A deletion can fail without raising an error.

6. Spawn `agent(subAgent=tasklist-sweeper, title=Dedup and renumber tasklist)` in the background, naming the backlog file's absolute path in the dispatch prompt.

   - Do this once the append has succeeded, regardless of whether every delete also succeeded.

## Reporting

- All deletes succeeded: report how many tasks were offloaded. Name any named id excluded at step 1 (not found, or not `pending`/`in_progress`) as skipped.

- The append failed (non-zero exit): report the write failure and stop. No task was deleted and no sweeper was spawned.

- Any delete failed: name every failed task id and its error.

  - Warn that each one now exists in both the backlog file and the session tasklist until the caller resolves it by hand.

- Empty selection: report that nothing was offloaded. No file write, no sweeper spawn.

## Hard rules

- Never read the backlog file - this skill only appends.
- Never write to the backlog file except by appending new entries - no edit, no delete, no rewrite of an existing line.
- Never delete a session task before its entry has been appended.
- Never skip checking a delete's result for failure.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
