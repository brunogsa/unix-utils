---
name: brainstorm-why
description: "Interview the user on the why/what (business and product framing, never the how), then offer to-spec. USE when user says 'brainstorm', or asks to scope, frame, or define what to build. Writes no documents. Never for code, bug fixes, or review."
---

# Brainstorm Why

Ask who needs what, why now and how the user will recognize success. Pass the agreed answers to `to-spec`.

Do not produce a document such as `spec_<slug>.md` or a plan. Do not dispatch a writer, editor, or reviewer.

Leave the working tree unchanged.

Leave solution choices to `brainstorm-how`. It needs an agreed problem definition and uses the approved spec when one exists.

## Usage

`/brainstorm-why` takes no arguments. Start with an idea, never a document.

## Skills to load

- Load `proof-standards` before asking the success question so the answer names proof the end user can observe.

## Process

Use [tasklist](../tasklist/SKILL.md) to add one `[Reminder]` per step. Follow the order below even when all reminders are already present.

### 1. Run the interview

Invoke [interview-for-decisions](../interview-for-decisions/SKILL.md) to define the problem. Supply the starting context, notes path and brief path below.

- **Start** with the original request and what you learned by inspecting the relevant code.
- Keep notes in `<scratchpad>/notes.md` throughout the interview. Use the scratchpad directory named in this session's system prompt.
- Have the interviewer write the [problem brief](../../formats/brief.md#problem-brief) to `<scratchpad>/brainstorm-why-brief.md` at close. Use the path it returns.

Limit questions to the problem, goal, success metrics, beneficiaries and constraints. Include the acceptance criteria end users can observe and how each could fail.

Before drafting testable acceptance criteria for users (UTACs), use the `test-standards` checklist to find failures and corner cases users can observe. Add any others the workflow reveals.

Record the list, IDs and outcomes each criterion covers in the brief. Use the groups in [acceptance criteria](../../formats/tac.md).

Ask only about unresolved decisions that affect the requirements.

If the user or your draft raises a solution, design, layout or tool choice, identify it as a HOW in one line.

Save the HOW question for the brief under `## Open questions` in `notes.md`. Then return to the unresolved WHY question and ask it.

`to-spec` lists deferred HOW questions under `### Deferred design questions`. Once the problem is clear, `brainstorm-how` addresses them.

If the user answers a HOW during this interview, record only the deferred question and ask the WHY again. Separate the HOW from any draft that mixes WHY and HOW.

When success is settled, ask what the end user observes that proves it, and record the answer in the brief.

Accept "tests pass" only for a refactor. Otherwise, ask once more what the end user observes. If still unanswered, defer the question as the interview rules require at closing.

The answer tells you what evidence to list at the end of each branch in the spec criteria's Proofs trees. Passing tests alone cannot establish what the end user experiences.

If the request appears to contain separable parts, follow [`references/decompose-scope.md`](references/decompose-scope.md).

### 2. Offer `to-spec`

Use the [client question tool](../personal-environment/SKILL.md) once to offer [to-spec](../to-spec/SKILL.md) to write the spec. Put the recommended answer first and always allow a free-text "something else" response.

Do not run `to-spec` until the user picks it.

Skip `/clear` before the handoff. `to-spec` needs both this session's context and its scratchpad.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Skip it during a run. Follow the steps above and regenerate the diagram whenever the flow changes.
