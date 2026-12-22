---
name: hook-standards
description: "Use when writing, registering, reviewing or testing Claude Code or Codex CLI hooks, including changes to event matchers or blocking decisions. This skill writes no files."
user-invocable: false
instructions-budget: 6
---

# Hook standards

[Script standards](../script-standards/SKILL.md) cover script naming, language and standalone commands. [Test standards](../test-standards/SKILL.md) cover test design.

## Registration and tests

- [Instruction] Choose the narrowest event and matcher that cover every intended hook call.
  - [Why] A broad match can interrupt unrelated work. A narrow match that misses a tool leaves its actions unchecked.

- [Instruction] Register equivalent behavior in Claude Code and Codex CLI, documenting the fallback where a client lacks support.
  - [Why] A user switching clients can otherwise lose a safeguard without knowing it.

- [Instruction] Test each client's registered hook command with inputs that should and should not trigger its effect.
  - [Why] Calling a handler directly can hide a missing command, a wrong matcher or a wrapper that changes the exit code.

  - [Example] A test finds the guard only on shell calls. The registered hook command blocks a forbidden request and lets an allowed request proceed.

## Execution

- [Instruction] Follow the client's protocol for the event's input, stdout, stderr, exit codes and blocking decisions.
  - [Why] A client can ignore a denial if the hook sends it through the wrong channel.

- [Instruction] Set an explicit allow or block outcome for malformed input and hook failures.
  - [Why] An accidental default can let a failed guard approve an action or let a broken reminder halt a session.

- [Instruction] On repeated calls, skip work whose result is still valid.
  - [Why] Repeating a scan slows every tool call. Repeating a write can duplicate a notification or record.
