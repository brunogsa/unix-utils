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

- With an explicit `sid`, run the Codex session audit with that ID first.
  - Use the Claude Code session audit for that ID only if the command exits 3 (Codex session not found).

- With no `sid`, use the audit for the current tool. In a nested session, the harness's `scripts/get-agent-vendor.py` reads the recorded vendor choice.

## Per-tool workflows

- [Instruction] Read [references/codex.md](references/codex.md) when running under Codex, or first whenever an explicit `sid` is given.
  - [Why] It holds the Codex session audit command and the Codex dispatch call for a Claude Code session audit.

- [Instruction] Read [references/claude-code.md](references/claude-code.md) when running under Claude Code with no `sid`, or when the Codex audit command exits 3.
  - [Why] It holds the Claude Code session audit, which resolves the session ID and dispatches `session-auditor`.
