---
name: dispatch-and-verify-agents
description: "Choose, dispatch, or verify a subagent for a scoped task. Accepts prepared inputs and returns the dispatch result or verification evidence."
user-invocable: false
---

# Dispatch and verify agents

Accept the scoped task and prepared inputs for dispatch, or the agent report and its artifacts for verification. Apply the rules below and return the dispatch result or fresh verification evidence.

- [Instruction] Read [references/claude-code.md](references/claude-code.md) before dispatching when running under Claude Code.
  - [Why] It holds the `Agent` description format that only Claude Code uses.

- [Instruction] Read [references/codex.md](references/codex.md) before dispatching when running under Codex.
  - [Why] It holds the commentary line Codex needs before `spawn_agent`, since its UI shows no dispatch label.

## Subagents

- [Instruction] **CRITICAL: Default to parallel fan-out** -- when a task splits into independent chunks (one per file/module/target/ERP/service), dispatch one subagent each, all in a single message.
  - [Why] Wall-clock, not token spend, is the real cost of serializing independent chunks.
  - [Example] Bad: a 6-task wave run serially because the plan lists it in order. Good: group pending tasks by files touched, then dispatch every file-disjoint group at once.

- [Instruction] Execute any TaskList item whose goal diverges from main's (e.g. `[Side]`/`[Scout]`) through a subagent, or `lateral-session` only if I ask for a new session, window or tmux - never inline.
  - [Why] Inline execution pulls the off-goal task's files into the main context, taxing the budget the actual goal needs.

- [Instruction] Route a change to the [TDD chain](../test-driven-development/SKILL.md) when you can name an input for which the pre- and post-change versions behave differently, and to `direct-coder` when you cannot.
  - [Why] With no such input there is no RED to write, so a TDD cycle manufactures a test that asserts the text you typed.

- [Instruction] Never route a document, spec, plan, or other non-code artifact edit through the TDD chain - TDD applies to code only, even when a distinguishing input can be named.
  - [Why] Tests over prose have a bad ROI - authoring and maintaining them costs more than the regressions they'd ever catch.

- [Instruction] Run a permission-gated action (commit, push, reply) in main even when its task is delegated - hand the subagent everything else.
  - [Why] Permission UIs only render in main, so a subagent cannot complete one at all - a harness limit.

- [Instruction] Size every dispatch to finish well inside the 64-turn subagent cap - 4-6 files per mechanical batch, an explicit stop criterion for any collection or checker loop.
  - [Why] Five sessions hit the cap or a silent 45-minute agent, each losing the whole slice's work.

- [Instruction] Treat a turn-cap stop, or a subagent with 16 minutes of no transcript writes from it or its children, as a stall - kill it, re-dispatch smaller.
  - [Why] A healthy subagent's longest silence is under 10.2 minutes in 99% of runs, so waiting past 16 buys only wall-clock.

- [Instruction] Treat a subagent running past 32 minutes as a soft-limit breach - decide whether to split its scope or treat it as stuck, rather than letting it run on unexamined.
  - [Why] Half of all subagents finish within 3.3 minutes, so a run past 32 means a scope too big or a stall.

- [Instruction] Identify each dispatch using its brief goal, task number if assigned, and effective model and effort in your tool's format from its reference.
  - [Why] The user can audit what each agent is doing and the tier it uses as it starts.

- [Instruction] **CRITICAL: Spawn a fresh-context subagent when writing-session bias would distort the check** -- verification, semantic match, or quality judgment over your own output.
  - [Why] In-session reading carries "I already convinced myself" residue; a subagent sees only the artifact + the question.

- [Instruction] **Verify every subagent claim** -- check a mutation against the artifact (diff, file, output); re-run a finding at higher tier/effort, or across two subagents cross-checked in main.
  - [Why] Re-reading its files in main burns the context the delegation saved, so the check has to run outside main too.
  - [Example] A finding the user repeats back to you is still that subagent's claim, not evidence - it earns the same check.

## Review loops

- [Instruction] In any review loop, point the second and later rounds at the diff since the previous round, plus enough context to read it - never the whole artifact again.
  - [Why] A full re-review finds new nits in untouched text every round, so the loop never converges and each round re-pays the full read.
  - [Example] Over 22 days, spec-editor ran 282 times ($960) and spec-reviewer 142 times ($939); one session alone ran 146 editor and 105 reviewer dispatches.

- [Instruction] Send every finding you accept from one review round to the fixer in a single dispatch, never split across several.
  - [Why] Each extra fixer dispatch re-reads the whole artifact for a fraction of the work, and the split runs were most of those 282 editor dispatches.

- [Instruction] Give every review loop a round cap, and at the cap report what is left to the user instead of starting another round.
  - [Why] A prose loop without a stated cap kept running past to-spec's "2 reviews, no loop" line, and only the user can decide that leftovers are worth more rounds.
