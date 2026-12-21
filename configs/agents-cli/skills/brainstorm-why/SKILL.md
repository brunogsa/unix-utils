---
name: brainstorm-why
description: "Interview the user on the why/what (business and product framing, never the how), then offer to-spec. USE when user says 'brainstorm', or asks to scope, frame, or define what to build. Writes no documents. Never for code, bug fixes, or review."
---

# Brainstorm Why

Ask who needs what, why now, and how the user will recognize success. Hand the agreed answers to `to-spec`.

Do not produce a document such as `spec_<slug>.md` or a plan. Do not dispatch a writer, editor, or reviewer.

Leave the working tree unchanged.

Leave solution choices to `brainstorm-how`. It needs an agreed problem definition and uses the approved spec when one exists.

## Usage

`/brainstorm-why` takes no arguments. Start with an idea, never a document.

## Skills to load

- Load `proof-standards` before asking the success question so the answer names proof the end user can observe.

## Process

Use [tasklist](../tasklist/SKILL.md) to add one `[Reminder]` per step. Follow the order below even when all reminders are already present.

### 1. Pre-flight: detect the optional module

Run `~/unix-utils/configs/agents-cli/scripts/get-enabled-modules.py` through the `~/.claude` symlink and read its `arco=` line. Never edit the symlink target to change the result.

- If `arco=false`, skip to step 2 with no module selected. Never show the opt-in question.
- If `arco=true`, use the [client question tool](../personal-environment/SKILL.md) once to offer `sdd:sdd-grill` at interview end. Recommend an answer first and allow free text.

Ask only when the module is installed so the user can choose an option the machine can run.

If the user declines, skip all Arco calls for this run.

### 2. Run the interview

Invoke [interview-for-decisions](../interview-for-decisions/SKILL.md) with the problem-framing objective, seed, notes path and brief path below.

- Seed: use the raw request and what you learned by inspecting the relevant code.
- Notes: `<scratchpad>/notes.md` throughout, in the scratchpad directory named in this session's system prompt.
- Brief: `<scratchpad>/brainstorm-why-brief.md`, composed once when interview-for-decisions returns.

Ask only why/what questions: problem, goal and success metrics, who benefits, constraints, the user criteria the end user would observe, and their failure modes.

List user-visible failure scenarios and corner cases before drafting UTACs. Record the list, IDs and covered outcomes in the brief using the criterion groups in [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md).

Ask only about unresolved decisions that affect the requirements.

If the user or your draft raises a solution, design, layout or tool choice, identify it as a HOW in one line.

Park it under `## Open questions` in `notes.md` for the brief, then ask the unresolved WHY.

`to-spec` puts parked HOW questions under `### Deferred to brainstorm-how` so `brainstorm-how` can address them once the problem is clear.

When the user answers a HOW now, record only the HOW as parked and ask the WHY again. When a draft mixes WHY and HOW, split off the HOW.

When success is settled, ask what the end user observes that proves it, and record the answer in the brief.

A "tests pass" answer is valid only for a refactor. For any other delivery, re-ask once for what the end user observes, then park the question per the interview close rule.

The answer supplies the leaves of the spec criteria's Proofs trees. Passing tests alone cannot establish the outcome for the end user.

If the request appears to contain separable parts, follow [`references/decompose-scope.md`](references/decompose-scope.md).

### 3. Hand off

With no module selected, go straight to step 4.

If selected, call `sdd:sdd-grill` last. A nested skill can return control to the main context without resuming this skill (Claude Code bug https://github.com/anthropics/claude-code/issues/17351).

Do not schedule anything after that call that depends on this text remaining loaded.

The nested invocation experiment in unix-utils commit `b0f41b385b4961ae1528d4b923e3a5830841397b` measured 0 losses in 19 runs on 2.1.285 with a trivial child in a headless session.

Keep the precautions because the real module takes longer and requires interaction.

Before the call, in this order:

1. Create two tasklist `[Reminder]` entries. Include each full instruction inline with the resolved absolute scratchpad path.

   - Persist: "Write every finding `sdd:sdd-grill` produced into `<scratchpad>/notes.md` under its five fixed headings, and append them as their own section to `<scratchpad>/brainstorm-why-brief.md` with evidence. Do this before offering anything."

   - Offer: "Ask in an ask-me call, recommended first, whether to run `to-spec` next, with a free-text 'something else' option always open. Do not run it until the user picks it."

2. Refer to the user's `AGENTS.md` and own skills. State that they take precedence wherever they conflict with the nested skill's instructions.

   Never copy the preferences inline, since a copy drifts from `AGENTS.md`.

3. Invoke `sdd:sdd-grill` (the glossary's "load a skill").

This skill must record its own findings. Never delegate this to `to-spec`. The Persist reminder covers a return to the main context.

Continue the interview if the module is unavailable or fails. This includes a rename, removal, timeout, no response, 5xx, authentication failure or permission denial.

- Tell the user explicitly that the module failed and why.
- Run this skill's own interview path from step 2 to its close instead.
- Complete the Persist and Offer reminders, then finish as in step 4.

### 4. Offer `to-spec`

With no module selected, ask in an ask-me call, recommended answer first: write the spec with `to-spec`, or something else. Keep a free-text "something else" option always open.

Do not run `to-spec` until the user picks it.

Skip `/clear` before the handoff. `to-spec` needs both this session's context and its scratchpad.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Skip it during a run. Follow the steps above and regenerate the diagram whenever the flow changes.
