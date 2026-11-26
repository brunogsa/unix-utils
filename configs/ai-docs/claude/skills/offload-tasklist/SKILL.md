---
name: offload-tasklist
description: "Move not-done tasklist tasks into a tasklist file (tasklist.md in CWD, or --file <path>), then dispatch the tasklist-sweeper background agent to dedup and renumber. Trigger: /offload-tasklist, or when the user asks to offload tasklist entries."
---

# Offload Tasklist

Moves not-done tasks out of the current session's tasklist into a plain markdown backlog file, so tasks that diverge from this session's goal stop taking up tasklist space without being lost.

"The tasklist file" below means the path given with `--file`, or `tasklist.md` in CWD when none is given. A relative path resolves against CWD.

You append entries; you never read the file and never edit or delete an existing entry in it. All other mutation of the tasklist file (dedup, merge, renumber) is the `tasklist-sweeper` background agent's job, dispatched at the end of this skill.

## Usage

```
/offload-tasklist [--file <path>] [id...]
```

## Scope selection

- No arguments: select every task with status `pending`. An
  `in_progress` task is left untouched - a bare sweep must not yank a
  task out from under work already in flight.

- Named ids: select exactly those tasklist ids, drawn from `pending` or
  `in_progress`. Naming an id explicitly means the caller already knows
  they want it moved, even mid-flight.

- Selection empty (no pending tasks, or none of the named ids resolve):
  report plainly that nothing was offloaded, write no file, and spawn
  no sweeper - stop here.

## Steps

1. `tasklist` to enumerate candidates, then apply the scope rule above.

   - A named id absent from that live output, or present but not `pending`/`in_progress`, is excluded from selection right here.

   - So `tasklist read` in the next step only ever runs against an id already confirmed to exist and be selectable.

2. For each selected task, `tasklist read` it.

   - `tasklist` alone returns `subject`, `status`, `owner`, `blockedBy`, and `id`, but never `description`.

   - `tasklist read` is the only call that returns the body this skill needs to write into the file.

   - `tasklist read` also reports the task's blockers as a `Blocked by: #<id>[, #<id>...]` line, omitted when it has none.

   - Keep step 1's `tasklist` output on hand too, because step 3 needs it to resolve each blocking id to a title.

3. Append one entry per selected task to the tasklist file (create
   the file if missing). Never read the file first - appending is the
   only file operation this skill performs before dispatching the
   sweeper.

   Do this in two moves, never with the Write or Edit tool on the tasklist file itself. Write replaces the whole file - a real risk of clobbering entries this skill never read. Edit requires reading the file first, which the hard rule below forbids outright.

   - Write the whole batch with the Write tool to a fresh file in your session scratchpad directory, e.g. `<scratchpad>/offload-batch.md`.

   - Append it with one Bash call, `cat <scratchpad>/offload-batch.md >> <the tasklist file>`.

   Never type the entries into the Bash command itself (a heredoc, `echo`, `printf`) - the bash write guard blocks that, because typed text would skip the prose-format checker. A `cat` copy of an existing file passes once the guard runs the destination's format checker on the scratch file and it comes back clean.

   Entry format, exactly (matches `tasklist-sweeper`'s own contract):
   ```
   ### <local-id>. [<category>] <title>

   **Status**: in_progress

   **Depends on**: <title>[; <title>...]

   **Description**: <description body>
   ```
   - Header line: `### `, then digits, `. `, then `[`.

     - This is only the file's own entry marker.

     - It is distinct from the single-space ` <id>. [#<returned-id>][<category>] <description>` tasklist subject convention.

   - `<category>` and `<title>`: derived the same way as before - strip a tasklist subject's leading ` <id>. [#<returned-id>]`; what remains is `[<category>] <title>`.
   - `**Status**` line: include it only when the task's status is `in_progress`, written exactly as `**Status**: in_progress`.

     - Omit the whole line for a `pending` task - absent means pending, so never write `**Status**: pending`.

     - It sits right after the header line and before the `**Depends on**` line, one blank line between each.

   - `**Depends on**` line: include it only when `tasklist read` reported one or more blockers.

     - Resolve each blocking id to a title using step 1's `tasklist` output.

     - Apply the same `[<category>] <title>` stripping to that id's subject, then keep only `<title>` (drop the `[<category>]`).

     - Join multiple titles with `; `, chosen over `, ` because a title is far less likely to contain a semicolon than a comma.

     - Omit the whole line - never write `**Depends on**: none` - when the task has no blockers.

     - A blocking id absent from `tasklist`'s output (should not happen, since it enumerates every task) falls back to writing `task #<id>` as that reference's text, rather than failing the whole entry.

   - Before writing the batch, rewrite each description reference to a same-batch tasklist id (`#13`, `task 13`, `tasks 10 and 11`) as that task's quoted `<title>`.

     - The title is stripped the way the `**Depends on**` line strips it (category dropped).

     - A reference to an id not in the batch is left as-is.

     - This is the one deliberate exception to "verbatim" below. tasklist ids do not survive the sweeper's renumbering, so a kept id would point at the wrong entry or at nothing.

     - Titles do survive, the same reason `**Depends on**` uses titles.

   - `**Description**` line: `tasklist read`'s `description` field, written verbatim (apart from the rewrite above) starting right after the label, continuing unindented across as many lines as it needs.

     - The header regex (`### `, digits, `. `, `[`) is precise enough that a description's own text colliding with it is effectively impossible.

   - After the description text, write exactly one blank line before
     the next entry's header (or before EOF, for the batch's last
     entry) - never zero, never two or more. That fixed one-line
     separator is what lets `import-tasklist` strip exactly one
     trailing blank line back off and recover the description
     byte-identical, the same role the old format's three-space
     padding played.
   - `<local-id>`: this skill never reads the file, so it cannot know
     the next free id. Write provisional ids starting at 1 for this
     batch - the sweeper is the sole renumbering authority and
     resolves any collision with existing entries once it runs.

4. Once the append itself has succeeded (the Bash command exited 0), issue one `tasklist_update status=deleted` per appended task.

   - A non-zero exit means the append failed: issue no `tasklist_update` calls for this batch, and report the write failure instead.

   - Never delete before the append lands - a failed write must never lose a task outright.

5. `tasklist_update` returns a result object rather than throwing on failure (`success: false`, with `error: "Failed to delete task"` or `error: "Task not found"`).

   - Inspect every call's `success` field.

   - Watching only for a thrown error would silently swallow a well-formed delete request that still failed.

6. Spawn `agent(subAgent=tasklist-sweeper, title=Dedup and renumber tasklist)` in the background, naming the tasklist file's absolute path in the dispatch prompt.

   - Do this once the append has succeeded, regardless of whether every delete also succeeded.

## Reporting

- All deletes succeeded: report how many tasks were offloaded. If any
  named id was excluded at Step 1 (not found, or not `pending`/
  `in_progress`), name it as skipped rather than staying silent about
  it.

- The append itself failed (non-zero exit): report the write failure and stop.

  - No `tasklist_update` calls were issued, no sweeper was spawned, and no task in the tasklist was touched.

- Any delete returned `success: false`: name every failed task id and its `error`.

  - Warn that each one now exists in both the tasklist file and the tasklist until the caller resolves it by hand.

- Empty selection: report that nothing was offloaded. No file write,
  no sweeper spawn - see Scope selection above.

## Hard rules

- Never read the tasklist file - this skill only appends.
- Never write to the tasklist file except by appending new entries - no
  edit, no delete, no rewrite of an existing line.
- Never issue `tasklist_update status=deleted` before that task's entry has
  been appended.
- Never skip inspecting a `tasklist_update` result's `success` field.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
