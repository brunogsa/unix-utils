# Claude Code session audit

1. Use the ID the caller gives you. Otherwise, use the part of the session scratchpad path immediately before `scratchpad`.

2. If that ID is unavailable, find the nearest parent directory with a matching `~/.claude/projects/<encoded-cwd>/`. Use the newest `.jsonl` filename there without its extension.

   - Tell the user which ID was picked, since concurrent sessions can make this ambiguous.

3. Start `session-auditor` with only the ID as its prompt. Use the model specified in the agent’s frontmatter.
   Under Codex, use the dispatch call in [references/codex.md](codex.md). The agent follows [the Claude audit routine](../assets/subagent-prompt.md).

4. Return the absolute HTML path and the three-line headline the agent reports.
