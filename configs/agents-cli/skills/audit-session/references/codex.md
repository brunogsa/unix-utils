# Audit a session under Codex

## Codex session audit

Run the [Codex audit](../scripts/audit-codex-session.py) from the directory that should receive the report. Omit `"<sid>"` to use the current Codex thread ID.

```bash
python3 ~/unix-utils/configs/agents-cli/skills/audit-session/scripts/audit-codex-session.py "<sid>"
```

Link to the absolute HTML path the command prints. Codex builds the report from its local session log without asking subagents to analyze it.

The report includes cost estimates, recorded skill loads, all descendant subagents, total time spent in turns and the last recorded completion summary.

When the command exits 3, follow [the Claude Code session audit](claude-code.md).

## Claude Code session audit from Codex

In Codex, use `spawn_agent` to start `session-auditor` in step 3 of [the Claude Code session audit](claude-code.md).
