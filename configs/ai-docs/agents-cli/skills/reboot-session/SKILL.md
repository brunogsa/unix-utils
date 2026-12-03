---
name: reboot-session
description: "Hand this session's goal to a fresh session in the same CLI, folder and branch in a new tmux window, carrying its tasklist over. Trigger: /reboot-session, 'this session is too long', 'too many compactions', 'start a fresh session to continue'."
---

# Reboot Session

Moves a rotted session's goal into a fresh session that starts with a clean context but keeps every piece of state: the open tasks, the notes, the tree and the branch.

It composes three skills and restates none of them:

- `offload-tasklist` moves the open tasks into a tasklist file of their own.

- `lateral-session` opens the new tmux window.

- `import-tasklist` runs first in the new session.

Why: a session past hundreds of compactions loses its grip on the goal, and doing this sequence by hand once taught the gotchas this skill encodes.

## Usage

```
/reboot-session
```

The user typing it, or asking for the same thing in their own words, is the explicit ask `lateral-session` requires.

It takes no `--auto` flag: it asks the user nothing, and a step that cannot proceed stops and reports instead.

## Steps

1. **Check tmux before touching anything.** Run `printenv TMUX`.

   - Empty output: stop and tell the user the reboot needs tmux. Offload nothing.

   - Why: `lateral-session` refuses outside tmux, and a refusal after the offload would leave the tasks only in the tasklist file with no session to import them.

2. **Write down what lives only in your head.**

   - Track pending actions under the [tasklist rules](../track-session-tasks/SKILL.md). When an action has no eligible task or parent sub-step, record its state and next action in notes.md.

     - Example: record how to restore a local service’s settings in its eligible task or handoff notes.

   - Every finding or decision not yet in `notes.md` goes there, under its usual heading.

   - Why: only the tasklist and the scratchpad reach the new session; anything else is lost.

3. **Gather the prompt's facts while the tasks still exist.**

   - `tasklist read` each `in_progress` task, for where it stands and its next action.

   - Read each task's `metadata`. The offload carries only the subject, status, blockers and description, so any metadata a resumed step needs goes into the prompt's in-flight section.

   - Note every step-shaped skill still mid-run and the step it reached, so the new session can reload it.

   - For each worktree this goal touched, run `git -C <path> rev-parse --abbrev-ref HEAD`, `git -C <path> rev-parse HEAD`, and `git -C <path> status --short`.

   - Collect every standing constraint the user gave this session, such as secrets, PII, headroom, git rules and "never push" lists. Quote the user's wording where they gave one.

4. **Offload every open task by id into a file of its own.** Run `offload-tasklist --file <your scratchpad>/reboot-tasklist.md`, naming the id of every `pending` and every `in_progress` task.

   - Leave out only this skill's own `[Reminder]` entries. Reminders of another mid-run skill go too.

   - Why the ids: a bare `/offload-tasklist` skips `in_progress` tasks, and those are the ones the goal most needs moved. Their entries keep the `in_progress` status, so they come back in flight.

   - Why the file: the CWD's `tasklist.md` can hold older backlog from other offloads.

   - A file holding only this batch lets the new session import all of it, and nothing else, without naming ids.

   - Why the scratchpad: the prompt already sends the new session there, and the repo gets no untracked file.

   - The append failed: stop. No task left the tasklist, so report the failure and launch nothing.

5. **Wait for the offload's `tasklist-sweeper` to finish.** Its completion notification is the signal.

   - Why: the sweeper rewrites and renumbers the file in the background. An import that reads the file mid-sweep hands its own sweeper ids that point at the wrong entries.

6. **Write the prompt** to `<your scratchpad>/reboot-handoff.prompt.md`, from the template below.

   - Point at files by absolute path; never paste their contents.

   - Name every task by its quoted title, never by a tasklist or local id, since neither id survives the move.

   - Check the size with `wc -c`. Keep it under 32 KiB, well inside the 128 KiB single-argument cap `lateral-session` names.

7. **Launch** with `lateral-session`'s Launch command, passing this session's working directory as `<repo-dir>`.

   - The prompt carries no worktree lines, because the new session works the same tree and branch.

   - Read the launch result with `lateral-session`'s result table.

   - A refused or failed launch leaves the tasks only in `reboot-tasklist.md`. Tell the user, and offer to run `/import-tasklist --file <your scratchpad>/reboot-tasklist.md` here to bring them back.

8. **After the launch, hand over and stop.**

   - Tell the user `lateral-session`'s one line about the window closing at once.

   - The user reports the window closed at once: the start failed, and the batch still waits in `reboot-tasklist.md`.

     - Relaunch with the same prompt file, or, if the user would rather stay, run `/import-tasklist --file <your scratchpad>/reboot-tasklist.md` here.

   - Stop working the goal in this session. Both sessions share one tree, so a second writer races the first.

   - Never read the new window back.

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

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
