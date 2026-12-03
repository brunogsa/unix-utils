---
name: import-tasklist
description: "Load tasklist entries (default tasklist.md in CWD, or --file <path>) back into the current session's tasklist. Trigger: /import-tasklist, or when the user asks to reimport, restore, or pull back specific tasklist entries."
---

# Import Tasklist

Pulls entries out of a plain markdown backlog file and recreates them as tasklist tasks in the current session - the reverse of `offload-tasklist`.

"The tasklist file" below means the path given with `--file`, or `tasklist.md` in CWD when none is given. A relative path resolves against CWD.

You read the file and create tasks from it; you never edit or delete anything in it. All mutation of the tasklist file (removing the entries you just imported, dedup, renumber) is the `tasklist-sweeper` background agent's job, dispatched at the end of this skill.

## Usage

```
/import-tasklist [--file <path>] [local-id...]
```

## Entry format

Each entry is a Markdown header line, an optional Status line, an optional Depends-on line, and a Description line - the same contract `offload-tasklist` writes and `tasklist-sweeper` maintains:

```
### <local-id>. [<category>] <title>

**Status**: in_progress

**Depends on**: <title>[; <title>...]

**Description**: <description body>
```

- Entry boundary: a line matches exactly `### `, digits, `. `, then
  `[`. That is the only signal that a new entry starts; nothing else in
  the file marks a boundary - blank lines inside a body are not
  boundaries.
- The `**Status**` line is optional: present only when the task was `in_progress` at offload time. Absent means `pending`.

- The `**Depends on**` line is optional: present only when the task had one or more dependencies at offload time.

  - It holds a `; `-separated list of the titles the task depends on. Absent entirely when it had none.

- The `**Description**` line is always present. Its text starts right
  after the label on that same line and continues, verbatim and
  unindented, across every following line up to the next entry's
  header (or EOF).
- Exactly one blank line separates a description's end from the next
  entry's header (or from EOF): `offload-tasklist` and
  `tasklist-sweeper` both always write it, never zero, never two or
  more. Strip exactly that one trailing blank line off the captured
  span before treating it as `description` - this is what recovers
  the original text byte-identical, regardless of whether the
  description's own content happens to end in blank lines of its own.

## Scope selection

- No arguments: select every entry in the file.
- Named local ids: select exactly the entries whose leading id matches
  one of the given numbers. A named id absent from the file (already
  imported, or never existed) is skipped and reported, not an error.
- Selection empty (file missing or empty, or none of the named ids resolve): report plainly and stop - no `tasklist_add`, no sweeper spawn.

## Steps

1. Check whether the tasklist file exists and is non-empty. If not, report there was nothing to import and stop here.

   - Make no `tasklist_add` call and spawn no sweeper.

2. Read the file and split it into entries on the header line (the
   entry-boundary rule above). Apply the scope rule to pick the target
   entries. If nothing is selected, report and stop per Scope selection.

3. For each selected entry, extract its three fields:
   - `status`: if a `**Status**` line is present, take the text after the label. Absent line means `pending`.
   - Depends-on titles: if a `**Depends on**` line is present, split it
     on `; ` into a list of titles. Absent line means an empty list.
   - `description`: the text starting right after the `**Description**` label on its own line, continuing verbatim across every following line up to the entry's end.

     - Strip the trailing one-blank-line separator (Entry format above) off.

     - The result is byte-identical to what `offload-tasklist` originally wrote via `tasklist read`.

On Codex, perform task creation, subject updates and dependency updates through `track-session-tasks` in the live scratchpad `tasklist.md`. The native calls below apply to Claude Code.

4. `tasklist_add` the task, passing the extracted `description`.

   - Its initial subject reuses the entry's local id for [tasklist numbering](../track-session-tasks/SKILL.md) as ` <local-id>. [<category>] <title>`.

   - The `[<category>] <title>` portion is already the header line's remainder after its leading `### <local-id>. `.

5. Once `tasklist_add` returns its new id, `tasklist_update` the subject to fold it in, producing the final shape ` <local-id>. [#<returned-id>][<category>] <title>`.

   - The entry's local id fills the ` <id>. ` slot in the [tasklist convention](../track-session-tasks/SKILL.md).

   - `tasklist_update` returns a result object rather than throwing on failure (`success: false`, with an `error` string). Inspect every call's `success` field.

   - Watching only for a thrown error would silently swallow a well-formed fold-in request that still failed, leaving the task's subject stuck at its unfolded ` <local-id>. [<category>] <title>` shape.

   - When the entry's `status` is `in_progress`, the same `tasklist_update` call also sets `status: in_progress` - one call, not two.

   - Any other non-absent value is unrecognized: leave the task `pending` and report the entry's local id and that value.

6. Track the local id of every entry that was successfully imported (`tasklist_add` returned an id, and its follow-up `tasklist_update` returned `success: true`).

   - An entry whose `tasklist_add` or `tasklist_update` failed keeps its line in the tasklist file.

   - It must never appear in step 8's removal list, nor in step 7's dependency resolution.

   - The two failures leave different states behind. A failed `tasklist_add` means no task exists yet, so the entry is the only record left.

   - A failed `tasklist_update` means a task already exists with its subject still unfolded, so the entry and the task now both exist side by side.

7. For every entry tracked as successful in step 6, resolve its Depends-on titles (from step 3) back into a dependency edge:

   a. Build one title→id-list map from a single fresh `tasklist` call, made after every selected entry has been attempted (steps 4-5).

      - By then it already covers a title that was never offloaded (or was already reimported earlier).

      - It also covers this batch's own newly created tasks, whose subjects were folded in back in step 5.

      - Derive each task's bare `<title>` from its subject the same way step 4 derives one from an entry's header: strip the leading ` <id>. [#<returned-id>]`, then drop the `[<category>]` that remains.

      - This matches how `offload-tasklist` wrote each Depends-on title in the first place.

      - An entry that failed step 4 or 5 never got its subject folded in, so it is never a resolution target even if some other entry's Depends-on line names its title.

      - Append to the list at a title's key rather than overwriting it, since two live tasks can share the same title.

   b. For each Depends-on title, look it up in that map. If exactly one id is listed, `tasklist_update addBlockedBy` on the entry's own new task id.

      - Match on the exact title string only - never a fuzzy or partial match.
   c. A title with an empty id list is unresolved. A title whose id
      list holds more than one entry (titles are not guaranteed
      unique) is also unresolved - never guess which one was meant.
      Either case:
      name it in the report (see Reporting) rather than silently
      dropping it. A no-match case is the one part of the original
      dependency graph that cannot come back - the task it pointed to
      no longer exists under that title anywhere this skill can see. An
      ambiguous-match case can still be restored by hand once the
      caller disambiguates.

8. Spawn `agent(subAgent=tasklist-sweeper, title=Sweep imported tasklist entries)` in the background.

   - Pass the tasklist file's absolute path, and the local ids from step 6 (successes only) as already-imported ids to remove.

   - Spawn it once, after every selected entry has been attempted (succeeded or failed) - never per-entry.

## What this skill never restores

A Depends-on title that resolves to no live task (step 7c) cannot be
restored - the task it pointed to is gone under that title, and there
is nothing left to match against. A title that resolves to more than
one live task is restorable, but only by hand, since guessing which
one was meant risks attaching the wrong dependency. Every other
dependency edge captured by `offload-tasklist` is restored.

## The post-offload duplicate-id window

Right after an `offload-tasklist` run, the tasklist file can briefly hold two entries sharing the same local id. `offload-tasklist` writes batch-local provisional ids starting at 1 without reading the file first. Only `tasklist-sweeper`'s background pass renumbers them into a unique, gapless sequence.

During that window, naming a specific local id is ambiguous - it may
match more than one entry. Prefer the no-args form (`/import-tasklist`
with no ids) over naming one during that window; no-args always takes
every entry regardless of id collisions, so it is unaffected by the
ambiguity that only affects id-based selection.

## Reporting

- Entries imported: report how many tasks were created, and name any
  requested local id that was skipped because it did not resolve.

- A `tasklist_add` failed for one or more entries: name every such local id and the error.

  - No task was created, so the entry is still the only record - the caller can simply retry it.

- A `tasklist_update` failed for one or more entries after its `tasklist_add` succeeded: name every such local id and the error.

  - Warn that each one now exists in both the tasklist file and the tasklist (with an unfolded subject) until the caller resolves it by hand.

  - Retrying would create a duplicate task.

- An entry carried a `**Status**` value other than `in_progress`: name its local id and the unrecognized value, and note the task was created as `pending`.

- A Depends-on title did not resolve (step 7c): name the importing entry's local id and the unresolved title.

  - If no task matched, note that the caller must add the dependency back by hand with `tasklist_update addBlockedBy` once the task it refers to turns up.

  - If more than one task matched, name every matching task id and ask the caller which one to attach the dependency to.

- Missing or empty file: report that there was nothing to import. No `tasklist_add` call was made, no sweeper was spawned.

- Empty selection with the file present (named ids given, none
  resolved): report plainly that nothing was imported. No sweeper
  spawn - see Scope selection above.

## Hard rules

- Never edit, delete, or rewrite any line already in the tasklist file - this skill only reads it.

- Never resolve a Depends-on title with a fuzzy or partial match - only an exact string match against step 7a's title→id map counts; report anything else as unresolved instead of guessing.

- Never call `tasklist_update addBlockedBy` for an entry before its own `tasklist_add` and subject-fold-in `tasklist_update` (steps 4-5) have both succeeded.

  - An entry tracked as failed in step 6 has no task id to attach a dependency to.

- Never spawn `tasklist-sweeper` more than once per invocation, and never before every selected entry has been attempted.

- Never skip inspecting a `tasklist_add` or `tasklist_update` result for failure.

  - Neither failure is safe to hand the sweeper.

  - A failed `tasklist_add` leaves no task, so passing that entry's local id would delete its only remaining record.

  - A failed `tasklist_update` leaves a task that already exists with an unfolded subject, so passing that entry's local id would hide the duplicate the caller still needs to resolve.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
