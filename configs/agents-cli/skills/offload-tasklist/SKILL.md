---
name: offload-tasklist
description: "Use for /offload-tasklist or requests to offload tasklist entries. Move unfinished tasks to tasklist.md in CWD or --file PATH. Dispatch tasklist-sweeper in the background to deduplicate and renumber."
---

# Offload Tasklist

Move unfinished tasks to a Markdown backlog file so the session tasklist holds only the work you want to keep there.

Keep the two lists separate.

- **The session tasklist** holds the live tasks in the current session.
- **The backlog file** is the file named by `--file`, or `tasklist.md` in the current working directory by default. Resolve relative paths from that directory.

Append new entries to the backlog file. Never read the file or edit or delete existing entries.

After you append the entries, the `tasklist-sweeper` background agent removes duplicates, merges entries and renumbers them.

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

- **Header line** starts with exactly `### `, digits, `. `, then `[`. Only this pattern starts a new entry.

  - Blank lines inside a description do not start a new entry.

  - Session task subjects use a different format with one leading space, ` <id>. [#<returned-id>][<category>] <title>`.

- **`<category>` and `<title>`** are what remains of a session task's subject after you remove the leading ` <id>. [#<returned-id>]`.

- **`**Status**` line** appears only for an `in_progress` task. Write exactly `**Status**: in_progress`. A missing line means `pending`. Never write `**Status**: pending`.

- **`**Depends on**` line** appears only when the task has one or more dependencies. Never write `**Depends on**: none`.

  - Join the blocking tasks' `<title>` values with `; `. Omit their categories.

  - [Why] Ids do not survive renumbering, and a title rarely contains a semicolon.

- **`**Description**` line** is required. Start the text immediately after the label. Copy the full description exactly, keeping all lines and adding no indentation.

- **Separator** means exactly one blank line after each description, before the next header or the end of the file. Never leave zero or two blank lines.

  - Removing that one blank line restores the description byte for byte.

- **Local ids** start at 1 after cleanup and increase by one in file order.

  - Until the sweeper runs, IDs can repeat because this skill assigns temporary IDs without reading the file.

- **Ordering** stays the same for existing entries. Add new entries at the end.

## Usage

```
/offload-tasklist [--file <path>] [id...]
```

## Scope selection

- With no arguments, select every `pending` task. Leave `in_progress` tasks in place to avoid interrupting ongoing work.

- When the caller names IDs, select only those tasks with status `pending` or `in_progress`. The explicit request allows moving active work.

- If the selection is empty, report that nothing was offloaded. Stop without writing a file or starting a sweeper.

## Steps

1. List the tasks and select the ones that meet the rules above.

   - Exclude named IDs missing from the list and tasks whose status is neither `pending` nor `in_progress`.

   - Keep this list for step 3, which uses it to look up each blocking task's title.

2. For each selected task, read the task to get its description and its blockers.

3. Append one entry per selected task to the backlog file (create the file if missing), in the format above. Never read the file first.

   Use the two steps below. Never use Write or Edit on the backlog file itself.
   Write would replace unread entries. Edit would require reading the file first, which this skill forbids.

   - Write the whole batch to a fresh file in your session scratchpad directory, e.g. `<scratchpad>/offload-batch.md`.

   - Append it with one shell call, `cat <scratchpad>/offload-batch.md >> <the backlog file>`.

   Never type entries into a shell command with a heredoc, `echo` or `printf`. The bash write guard blocks these forms because they bypass the prose-format checker.

   Follow these rules when preparing the entries.

   - Look up each blocking task's title by ID in the list from step 1.

   - If the list lacks a blocking ID, use `task #<id>` for that reference and keep the entry.

   - In descriptions, replace each reference to a task ID in this batch (`#13`, `task 13`, `tasks 10 and 11`) with that task's quoted `<title>`.

   - Keep references to IDs outside this batch unchanged.

     - Replacing references to tasks in this batch is the only exception to "verbatim".

     - [Why] Session ids do not survive the sweeper's renumbering, so a kept id would point at the wrong entry.

   - Start temporary local IDs at 1 for this batch. The sweeper renumbers entries if any IDs repeat.

4. Delete each appended task from the session tasklist only after the append command exits 0.

   - On a non-zero exit, report the write failure and leave every task in this batch in place.

5. Check each deletion result as your tool's reference describes. A deletion can fail without raising an error.

6. Start `agent(subAgent=tasklist-sweeper, title=Dedup and renumber tasklist)` in the background. Include the absolute path to the backlog file in the prompt.

   - Always start the sweeper after a successful append, even if a deletion failed.

## Reporting

- If every deletion succeeded, report how many tasks you offloaded. List each requested ID you skipped in step 1 because it was missing or outside `pending`/`in_progress`.

- If the append command returned a nonzero exit code, report the write failure and stop. You deleted no tasks and started no sweeper.

- If any deletion failed, list each affected task ID and its error.

  - Warn that each one now exists in both the backlog file and the session tasklist until the caller resolves it by hand.

- If no tasks qualified, report that you offloaded nothing. You wrote no file and started no sweeper.

## Hard rules

- Never read the backlog file. This skill only appends.
- Only append new entries to the backlog file. Never edit, delete or rewrite an existing line.
- Never delete a session task before its entry has been appended.
- Always check whether each deletion succeeded.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
