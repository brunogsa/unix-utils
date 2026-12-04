---
name: import-tasklist
description: "Load tasklist entries (default tasklist.md in CWD, or --file <path>) back into the current session's tasklist. Trigger: /import-tasklist, or when the user asks to reimport, restore, or pull back specific tasklist entries."
---

# Import Tasklist

Pulls entries out of a plain markdown backlog file and recreates them as tasks in the current session's tasklist - the reverse of `offload-tasklist`.

"The backlog file" below means the path given with `--file`, or `tasklist.md` in CWD when none is given. A relative path resolves against CWD. It is a different artifact from the session tasklist, the running session's live task list.

You read the backlog file and create session tasks from it; you never edit or delete anything in it. All mutation of the backlog file (removing the entries you just imported, dedup, renumber) is the `tasklist-sweeper` background agent's job, dispatched at the end of this skill.

## Usage

```
/import-tasklist [--file <path>] [local-id...]
```

## Backlog file format

The [offload-tasklist skill](../offload-tasklist/SKILL.md) defines the entry format: header, optional Status and Depends-on lines, Description, and the one-blank-line separator.

## Session tasklist operations

The steps name three tool-neutral operations on the session tasklist: **create a task**, **update a task** (subject, status, or blockers), and **list tasks**.

- Under Claude Code, read [references/claude-code.md](references/claude-code.md) for the Task tool calls behind each operation.
- Under Codex, read [references/codex.md](references/codex.md) for the `run-tasklist.py` commands behind each operation.

## Scope selection

- No arguments: select every entry in the file.

- Named local ids: select exactly the entries whose leading id matches one of the given numbers.

  - A named id absent from the file (already imported, or never existed) is skipped and reported, not an error.

- Selection empty (file missing or empty, or none of the named ids resolve): report plainly and stop - create no task, spawn no sweeper.

## Steps

1. Check whether the backlog file exists and is non-empty. If not, report there was nothing to import and stop here.

2. Read the file and split it into entries on the header line. Apply the scope rule to pick the target entries. If nothing is selected, report and stop per Scope selection.

3. For each selected entry, extract its fields:

   - `status`: the text after the `**Status**` label. Absent line means `pending`.

   - Depends-on titles: the `**Depends on**` line split on `; `. Absent line means an empty list.

   - `description`: the text after the `**Description**` label up to the entry's end, with the one-blank-line separator stripped off. The result is byte-identical to what `offload-tasklist` wrote.

4. Create a task with the extracted `description`. Its initial subject reuses the entry's local id for [tasklist numbering](../track-session-tasks/SKILL.md) as ` <local-id>. [<category>] <title>`.

   - The `[<category>] <title>` portion is the header line's remainder after its leading `### <local-id>. `.

5. Once the create returns its new id, update the subject to fold it in: ` <local-id>. [#<returned-id>][<category>] <title>`.

   - The entry's local id fills the ` <id>. ` slot in the [tasklist convention](../track-session-tasks/SKILL.md).

   - When the entry's `status` is `in_progress`, the same update also sets `status: in_progress`.

   - Any other non-absent value is unrecognized: leave the task `pending` and report the entry's local id and that value.

   - Check the update's result for failure. A missed failure leaves the subject stuck at its unfolded ` <local-id>. [<category>] <title>` shape.

6. Track the local id of every entry imported successfully (the create returned an id and its follow-up update succeeded).

   - An entry whose create or update failed keeps its entry in the backlog file. It never appears in step 8's removal list, nor in step 7's dependency resolution.

   - A failed create means no task exists yet, so the entry is the only record left.

   - A failed update means a task already exists with an unfolded subject, so the entry and the task now both exist side by side.

7. For every entry tracked as successful in step 6, resolve its Depends-on titles back into a dependency edge:

   a. Build one title→id-list map from a single fresh list-tasks call, made after every selected entry has been attempted (steps 4-5).

      - It covers tasks that were never offloaded, tasks reimported earlier, and this batch's own folded-in tasks.

      - Derive each task's bare `<title>` from its subject: strip the leading ` <id>. [#<returned-id>]`, then drop the `[<category>]`. This matches how `offload-tasklist` wrote each Depends-on title.

      - An entry that failed step 4 or 5 never got its subject folded in, so it is never a resolution target.

      - Append to the list at a title's key rather than overwriting it, since two live tasks can share a title.

   b. For each Depends-on title, look it up in that map with an exact string match. If exactly one id is listed, add it as a blocker of the entry's own new task.

   c. A title with an empty id list, or with more than one id, is unresolved - never guess which one was meant. Name it in the report.

      - A no-match title cannot come back: the task it pointed to no longer exists under that title.

      - An ambiguous match can still be restored by hand once the caller disambiguates.

8. Spawn `agent(subAgent=tasklist-sweeper, title=Sweep imported tasklist entries)` in the background.

   - Pass the backlog file's absolute path, and the local ids from step 6 (successes only) as already-imported ids to remove.

   - Spawn it once, after every selected entry has been attempted - never per-entry.

## The post-offload duplicate-id window

Right after an `offload-tasklist` run, the backlog file can briefly hold two entries sharing the same local id, until `tasklist-sweeper` renumbers them.

Before importing any entry, check the backlog for duplicate local ids. If any repeat, wait for the sweeper to complete and reread the backlog. Start creating tasks only after the local ids are unique.

## Reporting

- Entries imported: report how many tasks were created, and name any requested local id that was skipped because it did not resolve.

- A create failed: name every such local id and the error. No task was created, so the caller can simply retry it.

- An update failed after its create succeeded: name every such local id and the error.

  - Warn that each one now exists in both the backlog file and the session tasklist, with an unfolded subject.

  - The caller resolves each one by hand.

  - Retrying would create a duplicate task.

- An entry carried a `**Status**` value other than `in_progress`: name its local id and the value, and note the task was created as `pending`.

- A Depends-on title did not resolve (step 7c): name the importing entry's local id and the title.

  - If no task matched, note that the caller must add the blocker back by hand once the task it refers to turns up.

  - If more than one task matched, name every matching task id and ask the caller which one to attach.

- Missing or empty file: report that there was nothing to import. No task was created, no sweeper was spawned.

- Empty selection with the file present: report plainly that nothing was imported. No sweeper spawn.

## Hard rules

- Never edit, delete, or rewrite any line already in the backlog file - this skill only reads it.

- Never resolve a Depends-on title with a fuzzy or partial match - only an exact string match against step 7a's map counts.

- Never add a blocker to an entry's task before its create and subject fold-in (steps 4-5) have both succeeded.

- Never spawn `tasklist-sweeper` more than once per invocation, nor before every selected entry has been attempted.

- Never skip checking a create or update result for failure, because neither failure is safe to hand the sweeper.

  - Passing a failed create's local id would delete that entry's only remaining record.

  - Passing a failed update's local id would hide the duplicate the caller still needs to resolve.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
