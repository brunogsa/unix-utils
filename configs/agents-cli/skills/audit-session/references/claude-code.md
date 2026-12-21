# Claude Code session audit

1. Use the explicit ID when given. Otherwise take the segment immediately before `scratchpad` in the harness scratchpad path.

2. If the scratchpad ID is unavailable, find the nearest ancestor with a matching `~/.claude/projects/<encoded-cwd>/`. Use the newest `.jsonl` filename there without its extension.

   - Tell the user which ID was picked, since concurrent sessions can make this ambiguous.

3. Dispatch `session-auditor` with only the ID as its prompt. Let its frontmatter select the model.
   Under Codex, use the dispatch call in [references/codex.md](codex.md). The agent follows [the Claude audit routine](../assets/subagent-prompt.md).

4. Return the absolute HTML path and the three-line headline the agent reports.
