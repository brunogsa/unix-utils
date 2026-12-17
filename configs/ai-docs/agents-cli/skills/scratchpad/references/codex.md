# Session scratchpad in Codex

- [Instruction] When no scratchpad is named, use `codex_scratchpad.py` with the session ID to prepare `/tmp/agent-cli/codex/<sessionId>/scratchpad`.
  - [Why] A session keeps its scratch files across workspace changes, and the resolver reuses an existing legacy directory.

  - [Example] `python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/codex_scratchpad.py "$CODEX_THREAD_ID"`
