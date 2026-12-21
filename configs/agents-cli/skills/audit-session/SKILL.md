---
name: audit-session
description: "Audit one Claude Code or Codex CLI session's time, cost, work, and status in a self-contained HTML report. Defaults to the current session and accepts an optional session ID for a different or finished session."
user-invocable: true
---

# Audit Session

For discrepancies, check [transcript selection](scripts/session_transcripts.py), [usage calculations](scripts/usage_report_core.py), [timing helpers](scripts/) and [tests](scripts/tests/).

## Usage

```
/audit-session [sid]
```

## Choose the session

- With an explicit `sid`, run the Codex session audit with that ID first.
  - Use the Claude Code session audit for that ID only if the command exits 3 (Codex session not found).

- Without `sid`, use the current tool’s audit. In a nested session, `scripts/get-agent-vendor.py` reads which tool the session recorded.

## Per-tool workflows

- [Instruction] Read [references/codex.md](references/codex.md) when running under Codex, or first whenever an explicit `sid` is given.
  - [Why] It gives the Codex audit command and explains how to start a Claude Code audit from Codex.

- [Instruction] Read [references/claude-code.md](references/claude-code.md) when running under Claude Code with no `sid`, or when the Codex audit command exits 3.
  - [Why] It explains how to find the Claude Code session ID and start `session-auditor`.
