# Dispatch in Codex

- [Instruction] Post `⏺ <agent-type>(<goal> - <model> <effort>)` in commentary before each `spawn_agent`, leading the goal with the task number when one is assigned.
  - [Why] This line shows the user each agent’s goal, model and effort as it starts.
  - [Example] `⏺ direct-coder(Task 3 show dispatch details - gpt-6.2-sol low)`.
