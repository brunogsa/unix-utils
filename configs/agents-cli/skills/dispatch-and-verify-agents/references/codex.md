# Dispatch in Codex

- [Instruction] Post `⏺ <agent-type>(<goal> - <model> <effort>)` in commentary before each `spawn_agent`, leading the goal with the task number when one is assigned.
  - [Why] The user audits each dispatch's goal and tier from this line as the agent starts.
  - [Example] `⏺ direct-coder(Task 3 show dispatch details - gpt-6.2-sol low)`.
