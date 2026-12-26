---
name: lateral-session
description: Hand one side, spike or scout item to a new session in its own tmux window. USE only on an explicit ask such as 'open a new session', 'new window', 'in tmux' or 'start a session for this'.
---

# lateral-session

Open a separate tmux window for one item so the user can work on it while the main session continues.

## When to use

Use this skill only when the user explicitly asks for a new session, a new window or tmux for one side, spike or scout item.

Otherwise, send work outside the main goal to a subagent as usual.

The exception is `reboot-session`, which opens a new session for the main goal.

- Invoking `reboot-session` requests a new session. It transfers the whole goal because the old session can no longer track the context reliably.

## Before launching

1. Identify exactly one item.

   - If the user names no item or names two, ask which one to start with. Wait for the answer.

2. Identify the item's repository directory.

   - Use the main session's working directory unless the item belongs to another repo.

   - If the repo is unclear, ask first, then stop until answered.

3. Write the handoff prompt to a file in the session scratchpad directory named in the system prompt. Keep it outside the repo.

## What the prompt carries

- Quote the user’s request for the item.

- Include the findings so far so the new session can resume the work.

- List the paths to read instead of pasting file contents.

  - The receiving CLI reads the file itself. Only its path counts toward the argument size limit.

- If the main session summarized its history after the user explained the item, say so.

  - The summary may have omitted details the user gave earlier.

- Include worktree instructions only when the user requested isolation. Pass the verified base, intended destination and scope of any integration permission.

  - Have the new session use [git-worktrees](../git-worktrees/SKILL.md) to reserve, create and inspect its own task checkout with peak helpers. On queue or refusal, keep isolation and report the hold.

  - Integrate only the accepted tip into the authorized destination after rechecking both tips and exclusive ownership of its clean checkout.
    - After integration and confirmed writer exit, use `git-worktrees` for cleanup. Preserve the checkout and branch on uncertainty.

- Otherwise, leave worktree instructions out of the prompt. For edits in the current checkout, verify exclusive ownership and a clean index before starting.

## Choosing the target tool

The launcher detects the current CLI with `get-agent-vendor.py` and opens the same CLI. Omit `--tool` unless the user asks for a specific CLI.

- For "in Codex" or "in Claude", pass `--tool codex` or `--tool claude` before the repo directory.

- For "the other tool", run `~/unix-utils/configs/agents-cli/scripts/get-agent-vendor.py` and pass the one it does not print.

## Handing the task over

When moving tasks, run `offload-tasklist` here and `import-tasklist` in the new session. The new session reads the original scratchpad directly.

1. Run `printenv TMUX` before offloading. If the output is empty, stop and tell the user. Leave the tasks in place.

   - The launcher refuses to run outside tmux. If you offload first, the tasks may remain in a file no session imports.

2. Run `offload-tasklist --file <my scratchpad>/lateral-tasklist.md`, naming the id of each task that moves.

   - Without IDs, offload skips `in_progress` tasks. Naming those tasks preserves their status on import.

   - The current directory’s `tasklist.md` may contain older tasks. A separate file lets the new session import the entire batch without specifying IDs.

   - If the append fails, stop before launching. All tasks remain in the session tasklist.

3. Wait for the notification that `tasklist-sweeper` has finished.

   - The sweeper renumbers entries in the background. Importing during the sweep can select the wrong tasks.

4. Start the prompt with "Run `/import-tasklist --file <absolute path of the tasklist file>` first." Give absolute paths for this session’s `notes.md` and any other scratchpad files.

A refused or failed launch leaves the tasks only in the file. Tell the user, and offer to run `/import-tasklist --file <path>` here to bring them back.

## Launch

The [session launcher](scripts/lateral-session.py) starts the selected client. See [launcher tests](scripts/tests/) for supported arguments.

```
~/.claude/skills/lateral-session/scripts/lateral-session.py [--tool claude|codex] <repo-dir> <prompt-file>
```

- Omit the window name. The new session's title hook names the window.

- A successful launch exits 0 without output or a permission prompt.

- Works the same from `/Users/<user>/` and `/home/<user>/`.

After each launch, give the user this one-line message.

"if the window closed at once, the start failed; tell me and I re-open the entry."

If startup fails, the window closes within about 0.3 seconds and the error disappears. `new-window` still returns 0, so only the user can see the failure.

## Reading the result

| Result | What I do |
|---|---|
| Exit 0 | Close the item's tasklist entry, if it has one. An item with no entry leaves the tasklist unchanged. |
| Exit 2, `lateral-session: refused - not inside tmux` | Refuse. Do not fall back to a subagent. Leave the entry open and tell the user. |
| Exit 2, `lateral-session: refused - no such dir: <path>` | Name the path looked for. Leave the entry open. |
| Exit 2, `lateral-session: refused - unknown tool: <name>` | Name the tool passed and leave the entry open. Valid tools are `claude` and `codex`. |
| Exit 2, `lateral-session: refused - could not detect current tool` | Report the detector error. Leave the entry open until you identify the current tool or the user names one. |
| Exit 2, other `lateral-session: refused` message | Quote the argument refusal and leave the entry open. |
| Any other non-zero exit | Report that tmux's `new-window` failed, quote stderr and leave the entry open. |
| User later reports the window closed at once | Re-open the entry. |

If the new window shows a workspace trust prompt, the user answers it there.

## After the launch

- Answer follow-up questions about the item in the new window.

- Limit the main session to the request, the prompt it wrote, and the launch result.

  - Never read the window with `capture-pane` or a similar command. Its contents would distract the main session from its goal.
