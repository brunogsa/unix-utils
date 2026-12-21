# Audit a session under Codex

## Codex session audit

Run the following from the directory that should receive the report. Omit `"<sid>"` to use the current Codex thread ID.

```bash
python3 ~/unix-utils/configs/agents-cli/skills/audit-session/scripts/audit-codex-session.py "<sid>"
```

Link the absolute HTML path the command prints. The Codex report uses the local rollout without analysis subagents.
It includes cost estimates, observed skills, descendant subagents, turn timing and the last recorded completion summary.

When the command exits 3, follow [the Claude Code session audit](claude-code.md).

## Claude Code session audit from Codex

In Codex, use `spawn_agent` for the `session-auditor` dispatch in step 3 of [the Claude Code session audit](claude-code.md).
