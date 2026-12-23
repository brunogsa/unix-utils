---
name: brainstorm-why
description: "Use when the user says 'brainstorm' or asks to scope, frame or define what to build. Interview on why and what, save a local problem brief and offer to-spec. Leave design to brainstorm-how. Never for code, bug fixes or review."
---

# Brainstorm Why

Ask who needs what, why now and how the user will recognize success. Pass the agreed answers to `to-spec`.

Do not write a spec or plan or dispatch a writer, editor or reviewer.

Leave the working tree unchanged.

Leave solution choices to `brainstorm-how`. It needs an agreed problem definition and uses the approved spec when one exists.

## Usage

`/brainstorm-why` takes no arguments. Start with an idea, never a document.

## Skills to load

- Load `proof-standards` before asking the success question so the answer names proof the end user can observe.

## Process

Use [tasklist](../tasklist/SKILL.md) to add one `[Reminder]` per step. Follow the order below even when all reminders are already present.

### 1. Run the interview

Invoke [interview-for-decisions](../interview-for-decisions/SKILL.md) with the original request and what you learned by inspecting the relevant code.

Ask for a [problem brief](../../formats/interview-brief.md#problem-brief). Keep the interview open through the spec offer so the interviewer captures every reply in the same file.

Limit questions to the problem, goal, success metrics, beneficiaries and constraints. Include the acceptance criteria end users can observe and how each could fail.

Before drafting testable acceptance criteria for users (UTACs), use the `test-standards` checklist to find failures and corner cases users can observe. Add any others the workflow reveals.

Record the list, IDs and outcomes each criterion covers in the brief. Use the groups in [acceptance criteria](../../formats/tac.md).

Ask only about unresolved decisions that affect the requirements.

If the user or your draft raises a solution, design, layout or tool choice, identify it as a HOW in one line.

Defer the HOW under `## Open questions` in the brief. Keep any answer in the verbatim round without treating it as an agreed design. Ask the unresolved WHY again.

`to-spec` lists deferred HOW questions under `### Deferred design questions`. Once the problem is clear, `brainstorm-how` addresses them.

When success is settled, ask what the end user observes that proves it, and record the answer in the brief.

Accept "tests pass" only for a refactor. Otherwise, ask once more what the end user observes. If still unanswered, defer the question as the interview rules require at closing.

The answer tells you what evidence to list at the end of each branch in the spec criteria's Proofs trees. Passing tests alone cannot establish what the end user experiences.

If the request appears to contain separable parts, follow [`references/decompose-scope.md`](references/decompose-scope.md).

### 2. Offer `to-spec`

Use the [client question tool](../personal-environment/SKILL.md) once to offer [to-spec](../to-spec/SKILL.md) to write the spec. Put the recommended answer first and always allow a free-text "something else" response.

Once the interviewer records the choice and returns the brief path, run `to-spec` only if the user picked it. Pass that exact path so the writer gets the right interview even after earlier runs.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Skip it during a run. Follow the steps above and regenerate the diagram whenever the flow changes.
