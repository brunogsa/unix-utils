---
name: offload-tasklist
description: "Move not-done tasklist tasks into a tasklist file (tasklist.md in CWD, or --file <path>), then dispatch the tasklist-sweeper background agent to dedup and renumber. Trigger: /offload-tasklist, or when the user asks to offload tasklist entries."
---

# Offload Tasklist

Moves not-done tasks out of the current session's tasklist into a plain markdown backlog file, so tasks that diverge from this session's goal stop taking up tasklist space without being lost.

Two different artifacts appear below - never conflate them:

- **The session tasklist**: the live task list of the running session.
- **The backlog file**: the path given with `--file`, or `tasklist.md` in CWD when none is given. A relative path resolves against CWD.

You append entries to the backlog file; you never read it and never edit or delete an existing entry in it. All other mutation of the backlog file (dedup, merge, renumber) is the `tasklist-sweeper` background agent's job, dispatched at the end of this skill.

## Session tasklist operations

The steps name four tool-neutral operations on the session tasklist: **list tasks**, **read a task**, **delete a task**, and (in `import-tasklist`) **create** and **update** a task.

- Under Claude Code, read [references/claude-code.md](references/claude-code.md) for the Task tool calls behind each operation.
- Under Codex, read [references/codex.md](references/codex.md) for the `run-tasklist.py` commands behind each operation.

## Backlog file format

This section is the single definition of the backlog file format. `import-tasklist` and `tasklist-sweeper` read and write against it.

Each entry is a header line, an optional Status line, an optional Depends-on line, and a Description line, one blank line between each:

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

  - It holds the depended-on tasks' `<title>`s (category dropped), joined with `; `.

  - [Why] Ids do not survive renumbering, and a title rarely contains a semicolon.

- **`**Description**` line**: always present. The text starts right after the label and continues verbatim and unindented across as many lines as it needs.

- **Separator**: exactly one blank line after each description, before the next header or EOF - never zero, never two.

  - A reader strips exactly that one blank line to recover the description byte-identical.

- **Local ids**: after a sweep they form a gapless sequence starting at 1, in file order.

  - Between an offload and its sweep, ids can repeat, because this skill writes provisional ids without reading the file.

- **Ordering**: entries keep file order; new entries are appended at the end.

## Usage

```
/offload-tasklist [--file <path>] [id...]
```

## Scope selection

- No arguments: select every task with status `pending`. An `in_progress` task is left untouched - a bare sweep must not yank a task out from under work already in flight.

- Named ids: select exactly those session task ids, drawn from `pending` or `in_progress`. Naming an id explicitly means the caller already knows they want it moved, even mid-flight.

- Selection empty (no pending tasks, or none of the named ids resolve): report plainly that nothing was offloaded, write no file, and spawn no sweeper - stop here.

## Steps

1. List tasks to enumerate candidates, then apply the scope rule above.

   - A named id absent from that list, or present but not `pending`/`in_progress`, is excluded from selection right here.

   - Keep this list on hand: step 3 resolves each blocking id to a title from it.

2. For each selected task, read the task to get its description and its blockers.

3. Append one entry per selected task to the backlog file (create the file if missing), in the format above. Never read the file first.

   Do this in two moves, never with Write or Edit on the backlog file itself. Write replaces the whole file - a real risk of clobbering entries this skill never read. Edit requires reading the file first, which the hard rules forbid.

   - Write the whole batch to a fresh file in your session scratchpad directory, e.g. `<scratchpad>/offload-batch.md`.

   - Append it with one shell call, `cat <scratchpad>/offload-batch.md >> <the backlog file>`.

   Never type the entries into the shell command itself (a heredoc, `echo`, `printf`) - the bash write guard blocks that, because typed text would skip the prose-format checker.

   Offload-specific rules for filling the format:

   - Resolve each blocking id to its title from step 1's list.

   - A blocking id absent from that list falls back to `task #<id>` as that reference's text, rather than failing the whole entry.

   - Rewrite each description reference to a same-batch session id (`#13`, `task 13`, `tasks 10 and 11`) as that task's quoted `<title>`.

   - Leave a reference to an id outside the batch as-is.

     - This is the one exception to "verbatim".

     - [Why] Session ids do not survive the sweeper's renumbering, so a kept id would point at the wrong entry.

   - Write provisional local ids starting at 1 for this batch; the sweeper resolves any collision with existing entries.

4. Once the append has succeeded (the shell command exited 0), delete each appended task from the session tasklist.

   - A non-zero exit means the append failed: delete nothing for this batch, and report the write failure instead.

5. Check every delete's result for failure, as the reference for your tool describes - a delete can fail without raising an error.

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

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
