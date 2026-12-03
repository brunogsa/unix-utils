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

  - The prompt reaches the receiving CLI as a single argument. Keep it well under Linux's 128 KiB limit (`MAX_ARG_STRLEN`).

- A note that main compacted after the user explained the item, when that happened.

  - It tells the new session my findings may miss detail the user gave earlier.

- The git-worktree lines only when the user asked for isolation: create its own worktree, merge back when done, remove the worktree.

  - Without that ask, the lateral session works in the repo's own tree, with no worktree lines.

## Choosing the target tool

The launcher detects the current CLI with `get-agent-vendor.py` and opens the same CLI. Omit `--tool` unless the user asks for a specific CLI.

- For "in Codex" or "in Claude", pass `--tool codex` or `--tool claude` before the repo directory.

- For "the other tool", run `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-agent-vendor.py` and pass the one it does not print.

## Handing the task over

Add these flags when the user hands the current task to the other tool, so the new session starts with the open tasks, `notes.md` and scratchpad files.

- `--handoff-dest <dir>`: a hand-off folder I create, outside the source scratchpad, for example a new sibling directory.
  - Use the hand-off folder because Codex assigns the receiving session's ID only at startup. Its scratchpad lives at `/tmp/agent-cli/codex/<sessionId>/scratchpad`.

  - The prompt's first line tells the new session to adopt it: "Read `<dir>/tasklist.md` as your tasklist and `<dir>/scratchpad/notes.md` as your notes before anything else."

- `--tasklist <file>`: the tasklist to copy, landing as `<dir>/tasklist.md`.

- `--notes <file>`: my `notes.md`, landing as `<dir>/scratchpad/notes.md`.

- `--scratchpad <dir>`: my scratchpad, copied into `<dir>/scratchpad/`.

The copy finishes before the window opens, so the files are in the hand-off folder when the new session starts.

A missing tasklist, notes file or scratchpad refuses the launch before the window opens, so a hand-off never starts without its open tasks.

## Launch

```
~/.claude/skills/lateral-session/scripts/lateral-session.sh [--tool claude|codex] <repo-dir> <prompt-file>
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
| Exit 2, `lateral-session: refused - missing hand-off file: <path>` | Name the path. The window did not open and nothing was copied. Leave the entry open and write the missing file first. |
| Exit 2, `lateral-session: refused - missing hand-off scratchpad: <dir>` | Name the dir. The window did not open and nothing was copied. Leave the entry open. |
| Exit 2, `lateral-session: refused - hand-off copy failed into: <dir>` | Name the dir and say the copy may be partial. The window did not open. Leave the entry open. |
| Exit 2, other `lateral-session: refused` message | Quote the argument refusal and leave the entry open. |
| Any other non-zero exit | Name that it was tmux's `new-window` that failed, quote its stderr, leave the entry open. |
| User later reports the window closed at once | Re-open the entry. |

If the new window shows a workspace trust prompt, the user answers it there.

## After the launch

- Follow-up questions about the item are answered in the new window, not in main.

- Main learns only the request, the prompt it wrote, and the launch result.

  - Never read the window back (`capture-pane` or similar), so main's context stays on its own goal.
