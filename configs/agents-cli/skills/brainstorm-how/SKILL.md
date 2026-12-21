---
name: brainstorm-how
description: "Interview the user on the how (architecture, approach, alternatives, risks) for a settled problem, before a plan. USE on 'brainstorm how', 'brainstorm the HOW', 'how should we fix/build this'. Then offer to-plan. Not for why/what, code, review."
---

# Brainstorm How

Interview the user about architecture, approach and risks. Pass the agreed design to `to-plan`.

Do not write a document such as `plan_<slug>.md` or dispatch a writer, editor or reviewer agent.

Leave the working tree unchanged.

Start with the agreed problem. Do not reopen decisions made in `brainstorm-why`.

For a small change, an investigation document, ticket or thread can establish what to change and why. In that case, you can skip `brainstorm-why` and `to-spec`.

A spec can inform the interview but is optional.

## Design checks

Keep only the features, abstractions, configuration, tests and documentation the request requires. Each addition should meet a requirement or address a specific risk.

For each proposed user flow, script, process or integration, identify what can fail, which inputs sit at the limits and what unexpected states can arise.

Before committing to the design, define how the system should respond and recover in each case.

## Skills to load

- Load `proof-standards` at step 2 for the proof catalog and the rules that apply across categories.

## Usage

`/brainstorm-how` takes no arguments. Start only once the problem is settled.

Prefer an approved `spec_<slug>.md` in the current working directory.

Choose the source before step 1.

- **Exactly one `spec_*.md`**. Use it and print the resolved path.
- **Several**. Use the spec named in the invocation. Otherwise, number the options and ask the user to choose with the [client question tool](../personal-environment/SKILL.md).
- **None**. Use the settled problem from the conversation and any investigation documents, tickets or threads the user identifies.
  - If the problem or its purpose remains open, say so and suggest `brainstorm-why`. Do not interview the user about it here.

## Process

Use [tasklist](../tasklist/SKILL.md) to add one `[Reminder]` per step below. Creating a reminder does not authorize starting the step early.

### 1. Run the interview

Skip module selection. This skill uses no modules, so never run `get-enabled-modules.py`.

Never offer `sdd-grill-tech`, even with the Acme plugin installed.

`sdd-grill-tech` requires an Acme `domains/**/<initiative>/prd.md` with `status != draft`. This workflow never produces that file. A `spec_<slug>.md` in the current directory cannot satisfy the requirement.

Invoke [interview-for-decisions](../interview-for-decisions/SKILL.md) to settle how the solution will work. Supply the starting context, notes path and brief path below.

- **Start** with the approved spec if available. Otherwise use the conversation and any investigation documents, tickets or threads the user identifies. In both cases, inspect the affected code.

- Address every `**HOW:**` entry under `### Deferred to brainstorm-how` in the spec. Earlier stages deferred these questions to this interview.
- Keep notes in `<scratchpad>/notes.md` throughout the interview. Use the scratchpad directory named in this session's system prompt.
- Write `<scratchpad>/brainstorm-how-brief.md` once, when `interview-for-decisions` returns.

Limit the interview to how the solution works, including architecture, approach, alternatives, risks, mitigations and failure modes.

Base every question on the user's conventions in `AGENTS.md`, skills and code. Never import outside conventions.

For consequential designs, compare the options during the interview as [plan-standards](../plan-standards/SKILL.md) requires. Finish the comparison before approval.

Compare at least two viable options, including the chosen one, or explain why only one is feasible.

If a workaround recurs, reconsider the boundaries that made it necessary. For large or contested designs, obtain independent competing proposals before comparing them with the user.

For the Technical Decisions appendix, record the context, options and trade-offs in the brief. Explain what you chose, why, what follows from that choice and what remains undecided.

List technical failure scenarios and corner cases before drafting delivery criteria. Record risks, IDs and covered outcomes in the brief using the criterion groups in [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md).

Reuse the spec's IDs and coverage. Ask only about unresolved decisions that affect the design.

Ask what the system must do to show that the chosen approach works. Write each delivery criterion as a plan DTAC (`#### DTAC-n`).

When writing a plan without a spec, list failures and corner cases users can observe before drafting the testable acceptance criteria for users (UTACs).

`brainstorm-why` defines the user criteria. Asking again after a spec would reopen a settled decision.

`to-plan` passes this brief to `plan-writer`.

### 2. Settle the agreed proof list

Use `proof-standards` to select the applicable proof rows.

Build the proof list from the Proofs tree of each spec UTAC and each DTAC agreed in step 1.

Use the spec's answers to the following questions. Ask once for any missing answers.

- Read the **final-user verification** from the UTAC Proofs trees. It states what the end user can observe to verify success.

- For each missing item in the **proof list**, propose a specific artifact and describe what to look for in it.
  - Give its Planned Evidence Score out of 7, the planned method, and its Required Score from the applicable category in the proof catalog. Ask the user to confirm them.

- Read `Prod check after deploy: yes|no` in the spec's Executive Summary to see whether the user wants a **production check** after deployment. If missing, ask regardless of risk tier.

Use one ask-me call for all missing answers. Give the recommended answer first. Ask about the production check only in this call, never again during the run.

In `<scratchpad>/brainstorm-how-brief.md`, pair each confirmed proof with its criterion and record the user's answer about checking production.

`to-plan` copies each proof to its criterion's Proofs tree. It records the answer on the `Prod check after deploy: yes|no` line in the plan's Executive Summary.

Reusing answers here and in `to-plan` spares the user a repeat decision.

`plan-writer` reads the brief because this skill writes no plan.

### 3. Offer `to-plan`

Use one ask-me call to offer `to-plan` to write the plan. Put the recommended choice first and always allow a free-text "something else" answer.

Do not run `to-plan` until the user picks it.

Skip `/clear` because `to-plan` needs this session's context alongside `notes.md` and the brief.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Do not load it. The steps above take precedence. Regenerate the diagram whenever the workflow changes.
