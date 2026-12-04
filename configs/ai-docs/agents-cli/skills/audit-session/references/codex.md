# Audit a session under Codex

## Codex session audit

Run the following from the directory that should receive the report. Omit `"<sid>"` to use the current Codex thread ID.

```bash
python3 ~/unix-utils/configs/ai-docs/agents-cli/skills/audit-session/scripts/audit-codex-session.py "<sid>"
```

Link the absolute HTML path printed by the command. The local rollout provides cost estimates, observed skills, descendant subagents, turn timing, and the last recorded completion summary. The Codex report runs without analysis subagents.

When the command exits 3, follow [the Claude Code session audit](claude-code.md).

## Claude Code session audit from Codex

In Codex, use `spawn_agent` for the `session-auditor` dispatch in step 3 of [the Claude Code session audit](claude-code.md).
