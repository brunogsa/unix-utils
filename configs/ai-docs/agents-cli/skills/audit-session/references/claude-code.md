# Claude Code session audit

1. Use the explicit ID when given. Otherwise take the segment immediately before `scratchpad` in the harness scratchpad path.

2. When the scratchpad ID is unavailable, walk up to the nearest directory with a matching `~/.claude/projects/<encoded-cwd>/`, and take its newest `.jsonl` stem.

   - Tell the user which ID was picked, since concurrent sessions can make this ambiguous.

3. Dispatch `session-auditor` with the ID as its entire prompt and let its frontmatter select its model. Under Codex, [references/codex.md](codex.md) names the dispatch call. The agent follows [the Claude audit routine](../assets/subagent-prompt.md).

4. Return the absolute HTML path and the three-line headline the agent reports.
