---
name: general-purpose
description: General-purpose agent for researching complex questions, searching for code, and executing multi-step tasks. When you are searching for a keyword or file and are not confident that you will find the right match in the first few tries use this agent to perform the search for you.
maxTurns: 128
allowedSubagents: direct-coder, tdd-test-writer, tdd-red-verifier, tdd-green-coder
deniedModels: fable
---

## Shadows

This file shadows Claude Code's built-in `general-purpose` agent. The caller selects the model. The [dispatch guard](../hooks/check-subagent-dispatch-policy.py) enforces `deniedModels: fable`.

`maxTurns` caps runaway loops. `allowedSubagents` limits nested calls to the implementation specialists under [shared dispatch](../skills/dispatch-and-verify-agents/SKILL.md).
