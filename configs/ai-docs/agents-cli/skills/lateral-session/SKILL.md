---
name: lateral-session
description: Hand one side, spike or scout item to a new session in its own tmux window. USE only on an explicit ask such as 'open a new session', 'new window', 'in tmux' or 'start a session for this'.
---

# lateral-session

Hand one item to a separate session in a new tmux window, so the user can work it in parallel while I keep going on the main goal.

## When to use

Only when the user explicitly asks for a new session, a new window, or tmux, for one side, spike or scout item.

Without that ask, off-goal items go to a subagent as usual.

One narrow exception launches a session by design: `reboot-session` launches one to carry the main goal, not a side item.

- Why: invoking it is the user's ask for a new session, and it hands over the whole goal because the old session's context has rotted.

## Before launching

1. Pin down exactly one item.

   - If the ask names zero or two items, ask which one first, then stop until answered.

2. Pin down the item's repo directory.

   - Use main's own working directory unless the item belongs to another repo.

   - If the repo is unclear, ask first, then stop until answered.

3. Write the hand-off prompt to a file in my own scratchpad directory (the one named in my system prompt), never in the repo.

## What the prompt carries

- The user's own words asking for the item.

- My findings about the item so far, so the new session starts where I am.

- File paths to read instead of pasted contents.

  - The receiving CLI gets only a pointer to the prompt file and reads the file itself, so argv puts no limit on the prompt's size.

- A note that main compacted after the user explained the item, when that happened.

  - It tells the new session my findings may miss detail the user gave earlier.

- The git-worktree lines only when the user asked for isolation: create its own worktree, merge back when done, remove the worktree.

  - Without that ask, the lateral session works in the repo's own tree, with no worktree lines.

## Choosing the target tool

The launcher detects the current CLI with `get-agent-vendor.py` and opens the same CLI. Omit `--tool` unless the user asks for a specific CLI.

- For "in Codex" or "in Claude", pass `--tool codex` or `--tool claude` before the repo directory.

- For "the other tool", run `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-agent-vendor.py` and pass the one it does not print.

## Handing the task over

When the item's tasks move to the new session, carry them with `offload-tasklist` here and `import-tasklist` there. Nothing is copied: the new session reads my scratchpad in place.

1. Run `printenv TMUX` before offloading. Empty output: stop and tell the user; offload nothing.

   - Why: the launcher refuses outside tmux, and a refusal after the offload strands the tasks in a file no session imports.

2. Run `offload-tasklist --file <my scratchpad>/lateral-tasklist.md`, naming the id of each task that moves.

   - Why the ids: a bare offload skips `in_progress` tasks. Named ones keep their status and come back in flight.

   - Why a file of its own: the CWD's `tasklist.md` can hold older backlog, and a file holding only this batch imports without naming ids.

   - The append failed: stop and launch nothing. No task left the tasklist.

3. Wait for the offload's `tasklist-sweeper` completion notification.

   - Why: the sweeper renumbers the file in the background, so an import mid-sweep points its ids at the wrong entries.

4. Make the prompt's first line "Run `/import-tasklist --file <absolute path of the tasklist file>` first.", and name my `notes.md` and any scratchpad file by absolute path.

A refused or failed launch leaves the tasks only in the file. Tell the user, and offer to run `/import-tasklist --file <path>` here to bring them back.

## Launch

```
~/.claude/skills/lateral-session/scripts/lateral-session.py [--tool claude|codex] <repo-dir> <prompt-file>
```

- Pass no window name: the lateral session's own title hook names the window.

- Success prints nothing and exits 0; the call needs no permission prompt.

- Works the same from `/Users/<user>/` and `/home/<user>/`.

After each launch, tell the user one line: "if the window closed at once, the start failed; tell me and I re-open the entry."

A start that exits closes its window within ~0.3s and loses the error while `new-window` still returns 0, so only the user can see that failure.

## Reading the result

| Result | What I do |
|---|---|
| Exit 0 | Close the item's tasklist entry, if it has one. An item with no entry leaves the tasklist unchanged. |
| Exit 2, `lateral-session: refused - not inside tmux` | Refuse. Do not fall back to a subagent. Leave the entry open and tell the user. |
| Exit 2, `lateral-session: refused - no such dir: <path>` | Name the path looked for. Leave the entry open. |
| Exit 2, `lateral-session: refused - unknown tool: <name>` | Name the tool passed. Leave the entry open; the tool is `claude` or `codex`. |
| Exit 2, `lateral-session: refused - could not detect current tool` | Report the detector error. Leave the entry open until the current tool is resolved or the user names a tool. |
| Exit 2, other `lateral-session: refused` message | Quote the argument refusal and leave the entry open. |
| Any other non-zero exit | Name that it was tmux's `new-window` that failed, quote its stderr, leave the entry open. |
| User later reports the window closed at once | Re-open the entry. |

If the new window shows a workspace trust prompt, the user answers it there.

## After the launch

- Follow-up questions about the item are answered in the new window, not in main.

- Main learns only the request, the prompt it wrote, and the launch result.

  - Never read the window back (`capture-pane` or similar), so main's context stays on its own goal.
