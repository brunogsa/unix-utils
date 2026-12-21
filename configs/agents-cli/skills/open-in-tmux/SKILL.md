---
name: open-in-tmux
description: Run a command in a new tmux pane, or open a git diff in neovim's Diffview. USE for file/diff review ('open in tmux'/'new pane'/'review this'/'let me review'/'show me the diff', after 3 edit rejections) or streaming output ('tail log'/'show live').
---

# open-in-tmux

Run a shell command in the user's tmux session. Open files in nvim for review or stream live output with `tail -f`.
Wait for the user during file review. Keep working while they watch streaming output.

## How to invoke

The [pane launcher](scripts/open-in-tmux.py) handles commands. Use the [diff viewer](scripts/diffview-in-tmux.py) for Git comparisons. See the [tests](scripts/tests/) for examples.

```
~/.claude/skills/open-in-tmux/scripts/open-in-tmux.py <mode> <command>
```

`<command>` is the full shell command to run in the pane. The table shows common examples.

| Use case | Command |
|---|---|
| Review file at line | `"nvim +42 src/auth.ts"` |
| Review file at line + col | `"nvim '+call cursor(42,8)' src/auth.ts"` |
| Stream live output | `"tail -f /tmp/build.log"` |
| Watch a process | `"watch -n2 kubectl get pods"` |

`<mode>` controls where the command runs.

| Mode | Behavior |
|---|---|
| `vertical` | Split this session's pane side by side, even if the user is viewing a different pane. |
| `horizontal` | Stack panes by splitting the same pane as `vertical`. |
| `window` | Open a new tmux window and keep the current layout. |
| `pane:<N>` | Type the command into pane N's existing shell with send-keys, preserving its history and state. |

## Picking the mode

Choose a mode based on where the user wants the command to run.

- "vertical pane", "side by side" → `vertical`
- "horizontal pane", "below" → `horizontal`
- "new window" → `window`
- "pane 2", "send to pane 1" → `pane:<N>`

If the user asks for several panes at once, run the helper once per command with the matching mode.

## Reviewing a git diff (branch, or since a commit)

When the user says "let me review what you did", use this helper to open the whole branch diff or the diff since a commit.

```
~/.claude/skills/open-in-tmux/scripts/diffview-in-tmux.py [<ref>]
```

- Without `<ref>`, the helper compares the working tree with the repo's base branch. It tries origin/HEAD, then main, then master.
  - Neovim's `<leader>th` history uses the same base. `<leader>tD` shows the diff since the last push.

- With `<ref>`, the helper compares the working tree with the commit identified by a SHA, the output of `git merge-base`, a branch or a tag.
  - When the user says "since X", find the reference that corresponds to X and pass it to the helper.
  - For "Review this session" or "let me review" without an explicit reference, choose `<ref>` without asking the user.
  - Use the parent of the first commit *you* made this session.
  - The branch base can include unrelated history in a repo where you commit directly to the default branch.

The helper opens a `vertical` pane running `nvim -c 'DiffviewOpen <ref>'` in the repo root. Follow the **File review** instructions below.

## After every successful invocation

**File review** (nvim, diffview) requires waiting for the user's next message.

- They may edit the file in the pane.
- When they reply, re-read the file from disk and summarize the diff.
- E.g. "I see you replaced the early return at L42 with a guard clause; want me to extend my edit to match?"

**Streaming output** lets the user watch `tail -f` or a long-running command while you work.

- Do NOT pause or wait.
- Continue with the next steps immediately and check the output file yourself.
- Never ask the user to signal when the command finishes.

After each call, the script prints a reminder on stdout. Ignore that reminder when streaming.

## Outside tmux

If `$TMUX` is unset, the script exits non-zero and prints the command to stdout.

Tell the user "I can't open a tmux pane from here, but you can run the printed command yourself."

## What NOT to use this for

**Unsolicited streaming.** Open a viewer pane only when the user asks.

- For streaming, always `tail -f /tmp/file.txt` in the pane.
- Never re-run the original command (it exits when done, closing the pane immediately).

**Reviewing many diffs interactively.** Only the user can operate `vimreview` and the neovim diffview keymaps (`<leader>td/tD/th`) in an interactive terminal.

When the user asks to see a branch or commit diff, use `diffview-in-tmux.py` above. Leave `vimreview` to the user.
