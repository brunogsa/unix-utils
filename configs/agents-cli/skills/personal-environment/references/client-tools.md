# Client tools

Use the column for the running client. If the native tool is unavailable, name the fallback so the user knows what to expect.

| Term | Claude Code | Codex |
|---|---|---|
| tasklist | the Task tools | `run-tasklist.py`, per the `tasklist` skill's Codex reference |
| ask me / interview me | `AskUserQuestion` | Try `request_user_input_async`, then Plan-mode `request_user_input`. If neither is available, offer numbered options that allow multiple selections and end in `?`. |
| load a skill | the `Skill` tool | `$name`, or read the `SKILL.md` |
| subagent | `Agent` | `spawn_agent` |
| edit a file | Edit and Write | `apply_patch` |
| web search | WebSearch | the available web search tool |
| fetch a page | WebFetch | Use `curl -sL <url>` if no fetch tool is available. |
| publish a page | Artifact | Use a self-contained HTML file as the fallback. |

If your own verified Codex pane shows `⇧← to answer`, run `tmux send-keys -t "$TMUX_PANE" S-Left`.

## Nested sessions

When both clients appear in the environment, ask the question supplied by the SessionStart hook. Save the answer at the exact session-specific path in the prompt.

The two valid answers are `{"vendor": "codex"}` and `{"vendor": "claude"}`. The tool that identifies the client checks this override first.

## Worktrees

Base Codex worktrees on HEAD to match Claude Code. For parallel worktrees, look up the commit at HEAD once and use it for every worktree in the group.
