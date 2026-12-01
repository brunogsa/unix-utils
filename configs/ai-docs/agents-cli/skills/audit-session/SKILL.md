---
name: audit-session
description: "Audit one Claude Code or Codex CLI session's time, cost, work, and status in a self-contained HTML report. Defaults to the current session and accepts an optional session ID for a different or finished session."
user-invocable: true
---

# Audit Session

## Usage

```
/audit-session [sid]
```

## Choose the session

- With an explicit `sid`, run the Codex command with that ID first. Use the Claude
  workflow for that ID only if the command exits 3 (Codex session not found).
- With no `sid`, use the workflow for the current tool. In a nested session, the
  harness's `scripts/get-agent-vendor.py` reads the recorded vendor choice.

## Codex CLI

Run the following from the directory that should receive the report. Omit
`"<sid>"` to use the current Codex thread ID.

```bash
python3 ~/unix-utils/configs/ai-docs/agents-cli/skills/audit-session/scripts/audit-codex-session.py "<sid>"
```

Link the absolute HTML path printed by the command. The local rollout provides
cost estimates, observed skills, descendant subagents, turn timing, and the last
recorded completion summary. The Codex report runs without analysis subagents.

## Claude Code

1. Use the explicit ID when given. Otherwise take the segment immediately before
   `scratchpad` in the harness scratchpad path.
2. When the scratchpad ID is unavailable, use the `english-coach` fallback.
   Walk up to the nearest directory with a corresponding
   `~/.claude/projects/<encoded-cwd>/` and take the newest `.jsonl` stem. Tell the
   user which ID was picked since concurrent sessions can make this ambiguous.
3. Dispatch `session-auditor` with the ID as its entire prompt and let its
   frontmatter select its model. In Codex, use `spawn_agent` for this dispatch.
   The agent follows [the Claude audit routine](assets/subagent-prompt.md).
4. Return the absolute HTML path and the three-line headline the agent reports.
