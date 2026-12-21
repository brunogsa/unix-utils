---
name: reboot-session
description: "Hand this session's goal to a fresh session in the same CLI, folder and branch in a new tmux window, carrying its tasklist over. Trigger: /reboot-session, 'this session is too long', 'too many compactions', 'start a fresh session to continue'."
---

# Reboot Session

Continue the same goal in a fresh session with the open tasks, notes, tree and branch intact.

Three skills handle the transfer.

- `offload-tasklist` moves the open tasks into a tasklist file of their own.

- `lateral-session` opens the new tmux window.

- `import-tasklist` runs first in the new session.

After hundreds of summaries of the conversation, a session can lose track of the goal. These steps address problems encountered during a manual transfer.

## Usage

```
/reboot-session
```

Running the command or asking for the same thing in the user’s own words counts as the explicit request `lateral-session` requires.

This skill takes no `--auto` flag and asks no questions. If a step cannot proceed, stop and report why.

## Steps

1. **Check tmux before touching anything.** Follow step 1 of "Handing the task over" in `lateral-session`.

2. **Record any state the new session will need.**

   - Track pending actions under the [tasklist rules](../tasklist/SKILL.md). If an action fits no eligible task or sub-step, record its current state and next action in notes.md.

     - For example, record how to restore a local service's settings in its eligible task or handoff notes.

   - Add any missing findings or decisions to `notes.md` under their usual headings.

   - The new session receives only the tasklist and scratchpad.

3. **Gather the details for the prompt while the tasks still exist.**

   - Run `tasklist read` for each `in_progress` task to find its current state and next action.

   - Read each task's `metadata`. Only the subject, status, blockers and description transfer automatically. Include any metadata needed to resume work in the prompt's section on tasks in progress.

   - For every skill still working through a series of steps, note the skill and the step it reached so the new session can reload it.

   - For each worktree this goal touched, run `git -C <path> rev-parse --abbrev-ref HEAD`, `git -C <path> rev-parse HEAD`, and `git -C <path> status --short`.

   - Collect every standing constraint the user gave this session, including rules about secrets, personal data, machine capacity, Git and "never push" lists. Quote the user’s wording wherever available.

4. **Offload every open task by id,** following steps 2 and 3 of `lateral-session`'s "Handing the task over" with the file `<your scratchpad>/reboot-tasklist.md`.

   - List every `pending` and `in_progress` task ID, including reminders for other skills still running. Exclude only this skill's own `[Reminder]` entries.

5. **Wait for `tasklist-sweeper` to finish cleaning up the saved tasks**, as step 3 of that section requires.

6. **Write the prompt** to `<your scratchpad>/reboot-handoff.prompt.md`, from the template below.

   - Use absolute paths for files. Never paste their contents.

   - Quote each task’s title. Never use tasklist or local IDs, since neither survives the move.

   - Check the size with `wc -c`. Keep it under 32 KiB, well below the 128 KiB limit for one argument described by `lateral-session`.

7. **Launch** with `lateral-session`'s Launch command, passing this session's working directory as `<repo-dir>`.

   - Omit worktree lines from the prompt because the new session uses the same tree and branch.

   - Use the result table in `lateral-session` to interpret the launch result.

   - A refused or failed launch leaves the tasks only in `reboot-tasklist.md`. Tell the user, and offer to run `/import-tasklist --file <your scratchpad>/reboot-tasklist.md` here to bring them back.

8. **After the launch, hand over and stop.**

   - Tell the user `lateral-session`'s one line about the window closing at once.

   - If the user reports that the window closed at once, the launch failed. The tasks remain in `reboot-tasklist.md`.

     - Relaunch with the same prompt file, or, if the user would rather stay, run `/import-tasklist --file <your scratchpad>/reboot-tasklist.md` here.

   - Stop working toward the goal in this session. Both sessions share one tree, so simultaneous edits could overwrite each other.

   - Never read the contents of the new window.

   - Tell the user this window can close once the new session runs.

## The prompt template

Reproduce these sections in this order, filling every `<...>` placeholder.

```markdown
# Reboot hand-off: <the goal in a few words>

## The user's request

The user asked: "<the user's words asking for the reboot>".

The goal you carry on: "<the user's words that set this session's goal>".

Run `/import-tasklist --file <absolute path of reboot-tasklist.md>` first. Then carry on toward the goal in this same folder and branch; create no new worktree.

## Caveat

The previous session compacted <N times, or "many times" when the count is unknown>. Its notes may miss detail the user gave earlier. When a note and the code disagree, trust the code and re-verify.

## Where the state lives

The previous session's scratchpad, called SP below, is `<its absolute path>`. It is not your scratchpad: read from it, and write new scratch to your own.

- Working notes: `SP/notes.md`. Read it immediately after importing the tasklist.

- <each spec, plan, design or evidence file, by absolute path>: <one line on what it holds>.

## Repo state at hand-off

| Path | Branch | HEAD |
|---|---|---|
| `<absolute path>` (this folder) | `<branch>` | `<sha>` |

Uncommitted changes that belong to this goal: <paths, or "none">. Any other uncommitted path belongs to another session; never stage it.

Check each path with `git -C <path> status` before acting; the table may be stale.

## Where the in-flight tasks stand

**"<task title>"**:

- Done so far: <what landed, with paths and commit shas>.

- Next: <the exact next command or edit>.

<A skill that was mid-run: "Reload `<skill>`; it had reached step <N>, <step name>.">

## Standing constraints from the user

- <each constraint, in the user's wording where they gave one>.
```

## Flowchart (human-facing)

Skip the [flowchart](assets/flowchart.md) during a run. It helps human readers follow the steps above, which take precedence. Regenerate it whenever the flow changes.
