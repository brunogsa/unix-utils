# Session scratchpad in Codex

- [Instruction] When no scratchpad is named, use `codex_scratchpad.py` with the session ID to prepare `/tmp/agent-cli/codex/<sessionId>/scratchpad`.
  - [Why] Files stay available across workspaces. If the session already has an older directory, the script reuses it.

  - [Example] `python3 ~/unix-utils/configs/agents-cli/scripts/codex_scratchpad.py "$CODEX_THREAD_ID"`
