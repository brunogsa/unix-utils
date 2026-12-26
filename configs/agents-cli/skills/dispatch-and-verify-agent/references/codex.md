# Dispatch one agent in Codex

Start `harness-reviewer` with `fork_turns="none"` (legacy `fork_context=false`). The guard rejects inherited context and child calls from an identified reviewer. File restrictions rely on instructions.

- Post `⏺ <agent-type>(<goal> - <model> <effort>)` in commentary before each `spawn_agent`, leading the goal with the task number when one is assigned.
  - This line shows the user each agent’s goal, model and effort as it starts.
  - Example. `⏺ direct-coder(Task 3 show dispatch details - gpt-6.2-sol low)`.
