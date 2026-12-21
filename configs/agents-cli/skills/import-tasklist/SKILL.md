---
name: import-tasklist
description: "Restore entries to the current session's tasklist from tasklist.md in CWD or --file PATH. Trigger on /import-tasklist or requests to reimport, restore, or pull back specific tasklist entries."
---

# Import Tasklist

`import-tasklist` reverses `offload-tasklist`. It recreates entries from a Markdown backlog file as tasks in the current session.

Use the file named by `--file` as the backlog, or `tasklist.md` in the current working directory by default. Resolve relative paths from that directory. The session tasklist holds the live tasks.

Read the backlog file to create session tasks. Never edit or delete anything in it.

Only the `tasklist-sweeper` background agent removes imported entries, removes duplicates and renumbers the remaining entries. Start it at the end of this skill.

## Usage

```
/import-tasklist [--file <path>] [local-id...]
```

## Backlog file format

The [offload-tasklist skill](../offload-tasklist/SKILL.md) defines how to format the header, optional Status and Depends-on lines, Description, and single blank line after each entry.

## Session tasklist operations

Both clients let you **create a task**, **update a task** (subject, status, or blockers), and **list tasks** in the session tasklist.

- Under Claude Code, read [references/claude-code.md](references/claude-code.md) for the Task tool calls behind each operation.
- Under Codex, read [references/codex.md](references/codex.md) for the `run-tasklist.py` commands behind each operation.

## Scope selection

- With no arguments, select every entry in the file.

- If the caller gives local IDs, select exactly the entries that start with one of those IDs.

  - Skip and report any missing ID without treating it as an error. Someone may have imported it already, or it may never have existed.

- If the file is missing or empty, or no requested ID matches, report the empty selection and stop. Create no task and spawn no sweeper.

## Steps

1. Check whether the backlog file exists and is non-empty. If not, report there was nothing to import and stop here.

2. Split the file into entries at each header line. Select the entries requested above. If nothing matches, report that and stop.

3. Read the following fields from each selected entry.

   - Read `status` after the `**Status**` label. If the line is absent, use `pending`.

   - Split the `**Depends on**` line on `; ` to get the Depends-on titles. If the line is absent, use an empty list.

   - Read `description` after the `**Description**` label through the end of the entry. Remove one trailing blank line from each entry, including the last. Preserve every other byte `offload-tasklist` wrote.

4. Create a task with the extracted `description`. Its initial subject reuses the entry's local ID for [tasklist numbering](../tasklist/SKILL.md) as ` <local-id>. [<category>] <title>`.

   - Take `[<category>] <title>` from the header by removing the leading `### <local-id>. `.

5. Add the returned ID by updating the subject to ` <local-id>. [#<returned-id>][<category>] <title>`.

   - Use the local ID from the entry for ` <id>. ` in the [tasklist convention](../tasklist/SKILL.md).

   - When the entry's `status` is `in_progress`, the same update also sets `status: in_progress`.

   - For any other explicit status, leave the task `pending` and report the entry's local ID and the unrecognized value.

   - Check whether the update succeeded. If it failed, the subject still reads ` <local-id>. [<category>] <title>`.

6. Track an entry's local ID as a successful import only if creation returned an ID and the follow-up update succeeded.

   - Keep failed entries in the backlog. Exclude them when you restore dependencies in step 7 and list entries for removal in step 8.

   - If creation failed, the backlog entry is the only record of the task.

   - If the update failed, the backlog entry remains and the new task still has its original subject.

7. Restore the dependencies of each successful import from step 6 using its Depends-on titles.

   a. After attempting steps 4 and 5 for all selected entries, list tasks once. Map each title to a list of task IDs.

      - Include tasks never offloaded, earlier reimports and tasks from this batch whose subjects now include their returned IDs.

      - To recover the bare `<title>` that `offload-tasklist` wrote as a Depends-on title, strip the leading ` <id>. [#<returned-id>]`, then drop `[<category>]`.

      - Never use failed entries as blockers. If step 4 or 5 failed, there is no subject with a returned ID.

      - Append every ID to its title's list. Two live tasks can share a title.

   b. Look up each Depends-on title by exact string match. If the list contains exactly one ID, add that ID as a blocker of the new task.

   c. If no ID or multiple IDs match, report the title as unresolved. Never guess which task the caller meant.

      - If no task matches, the task no longer exists under that title.

      - If several tasks match, the caller can restore the dependency by hand after identifying the right task.

8. Spawn `agent(subAgent=tasklist-sweeper, title=Sweep imported tasklist entries)` in the background.

   - Pass the backlog file's absolute path and the local IDs of successful imports from step 6. Only those IDs qualify for removal.

   - Spawn the sweeper once after attempting all selected entries. Never spawn it per entry.

## The post-offload duplicate-id window

After `offload-tasklist` runs, two backlog entries can share a local ID until `tasklist-sweeper` renumbers them.

Before importing, check the backlog for duplicate local IDs. If any repeat, wait for the sweeper to finish and reread the backlog. Create tasks only once all local IDs are unique.

## Reporting

- Report the number of tasks created and list each requested local ID skipped because it did not match.

- For each failed creation, report the local ID and the error. The caller can retry because no task exists.

- If the update failed after creation, report each affected local ID and the error.

  - Warn that the entry remains in the backlog and the new task still has its original subject in the session tasklist.

  - Tell the caller to resolve each case by hand.

  - Retrying would create a duplicate task.

- For each explicit `**Status**` value other than `in_progress`, report the local ID, the value and the resulting `pending` status.

- For each unresolved Depends-on title in step 7c, report the importing entry's local ID and the title.

  - If no task matched, explain that the caller must add the blocker by hand once the task becomes available.

  - If more than one task matched, name every matching task ID and ask the caller which one to attach.

- If the file is missing or empty, report that there was nothing to import. Confirm that you created no tasks and spawned no sweeper.

- If the file exists but no entries match, report that you imported nothing and spawned no sweeper.

## Hard rules

- Never edit, delete or rewrite a line in the backlog file. This skill only reads it.

- Resolve a Depends-on title only by exact string match against step 7a's map. Never use fuzzy or partial matches.

- Never add a blocker to an entry's task until you have created the task and successfully added its returned ID to the subject (steps 4-5).

- Never spawn `tasklist-sweeper` more than once per invocation, nor before every selected entry has been attempted.

- Check every create and update result for failure. Never pass a failed entry to the sweeper.

  - If creation failed, passing the local ID would delete the only remaining record.

  - If the update failed, passing the local ID would hide the duplicate the caller still needs to resolve.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) illustrates the steps for human readers. Do not load it during a run. The steps above take precedence. Regenerate the diagram whenever the flow changes.
