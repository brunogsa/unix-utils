# Client tools

Use the column for the running client. Name the fallback when the native tool is unavailable so the user knows which behavior to expect.

| Term | Claude Code | Codex |
|---|---|---|
| tasklist | the Task tools | `run-tasklist.py`, per the `tasklist` skill's Codex reference |
| ask me / interview me | `AskUserQuestion` | `request_user_input_async`, else Plan-mode `request_user_input`, else numbered options, multi-picks, final `?`. Own verified pane showing `⇧← to answer`: `tmux send-keys -t "$TMUX_PANE" S-Left`. |
| load a skill | the `Skill` tool | `$name`, or read the `SKILL.md` |
| subagent | `Agent` | `spawn_agent` |
| edit a file | Edit and Write | `apply_patch` |
| web search | WebSearch | the available web search tool |
| fetch a page | WebFetch | fallback: `curl -sL <url>`, when no fetch tool is available |
| publish a page | Artifact | fallback: a self-contained HTML file |

## Nested sessions

When both clients appear in the environment, the SessionStart hook supplies a question and a session-specific path. Follow that prompt and save the answer at its exact path.

The two valid answers are `{"vendor": "codex"}` and `{"vendor": "claude"}`. The vendor resolver reads this override first.

## Worktrees

Base Codex worktrees on HEAD to match Claude Code. For parallel worktrees, resolve HEAD once and use that commit for every sibling.
