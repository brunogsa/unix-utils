---
name: dispatch-and-verify-agents
description: "Use before splitting work, choosing or dispatching a specialist, requesting an independent review or verifying agent output. Return the dispatch result or fresh verification evidence."
user-invocable: false
---

# Dispatch and verify agents

For dispatch, take the scoped task and prepared inputs. For verification, take the agent report and its artifacts. Apply the rules below and return the dispatch result or fresh verification evidence.

- [Instruction] Read [references/claude-code.md](references/claude-code.md) before dispatching when running under Claude Code.
  - [Why] It holds the `Agent` description format that only Claude Code uses.

- [Instruction] Read [references/codex.md](references/codex.md) before dispatching when running under Codex.
  - [Why] It holds the commentary line Codex needs before `spawn_agent`, since its UI shows no dispatch label.

## Subagents

- [Instruction] **CRITICAL: Default to parallel fan-out.** For independent tasks by file, module, target, ERP or service, dispatch one subagent per task in a single message.
  - [Why] Running independent tasks in sequence costs the user time even when token use stays the same.
  - [Example] Bad: a 6-task wave run serially because the plan lists it in order. Good: group pending tasks by files touched, then dispatch every file-disjoint group at once.

- [Instruction] Delegate TaskList items outside the main goal, including `[Side]` and `[Scout]`, to a subagent. Use `lateral-session` only on request for a new session, window or tmux.
  - [Why] Files for unrelated work take up context the main task needs.

- [Instruction] Use the [TDD chain](../test-driven-development/SKILL.md) if you can name an input that produces different behavior before and after the change. Otherwise use `direct-coder`.
  - [Why] Without such an input, a test can only check the text you typed. There is no RED to verify.

- [Instruction] Never use the TDD chain for documents, specs, plans or other non-code edits, even when you can name a distinguishing input.
  - [Why] Writing and maintaining tests for prose costs more than the regressions they catch.

- [Instruction] Keep actions that require permission, such as commits, pushes and replies, in the main session. Delegate the rest.
  - [Why] Only the main session displays permission prompts, so a subagent cannot complete these actions.

- [Instruction] Keep each dispatch well below 64 turns. Assign 4 to 6 files per mechanical batch and specify when each collection or checker loop must stop.
  - [Why] Five sessions lost all work on a task when an agent reached the cap or went silent for 45 minutes.

- [Instruction] Stop and redispatch a smaller task if an agent hits the turn cap or neither it nor its children write to the transcript for 16 minutes.
  - [Why] In 99% of healthy runs, the longest silence lasts under 10.2 minutes. Waiting past 16 wastes time.

- [Instruction] Treat 32 minutes as a soft limit. When an agent exceeds it, decide whether to split its task or treat it as stuck.
  - [Why] Half of all subagents finish within 3.3 minutes, so a run past 32 means a scope too big or a stall.

- [Instruction] Use the dispatch format in your tool's reference. Include a brief goal, the task number if assigned, and the effective model and effort.
  - [Why] The user can audit what each agent is doing and the tier it uses as it starts.

- [Instruction] **CRITICAL: Use a fresh-context subagent when author bias could distort verification, a semantic comparison or a quality judgment about your own work.**
  - [Why] A fresh agent sees only the artifact and the question, without the author's "I already convinced myself" bias.

- [Instruction] **Verify every subagent claim.** Check changes against the diff, file or output. Recheck findings at higher tier or effort, or run two subagents and compare in main.
  - [Why] Rereading the same files in the main session uses the context delegation saved.
  - [Example] A finding the user repeats back to you is still that subagent's claim, not evidence - it earns the same check.

## Review loops

- [Instruction] After the first review round, send only the diff since the previous round and enough context to understand it.
  - [Why] Repeated full reviews cost another read and prolong the loop with minor findings in unchanged text.
  - [Example] Over 22 days, spec-editor ran 282 times ($960) and spec-reviewer 142 times ($939); one session alone ran 146 editor and 105 reviewer dispatches.

- [Instruction] Send all findings you accept in one round to the fixer in a single dispatch.
  - [Why] Each extra dispatch makes the fixer reread the whole artifact, as the 282 editor runs above show.

- [Instruction] Set a round limit for every review loop. At the limit, report outstanding findings to the user and stop.
  - [Why] Loops exceeded to-spec's "2 reviews, no loop" limit. Only the user can decide whether more rounds are worth it.
