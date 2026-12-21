---
name: brainstorm-how
description: "Interview the user on the how (architecture, approach, alternatives, risks) for a settled problem, before a plan. USE on 'brainstorm how', 'brainstorm the HOW', 'how should we fix/build this'. Then offer to-plan. Not for why/what, code, review."
---

# Brainstorm How

Interview the user about architecture, approach and risks. Pass the agreed design to `to-plan`.

Do not write a document such as `plan_<slug>.md` or dispatch a writer, editor or reviewer agent.

Leave the working tree unchanged.

`brainstorm-why` defines the problem. Start with the agreed problem and leave those decisions closed.

For a small change, an investigation document, ticket or thread can establish what to change and why without running `brainstorm-why` and `to-spec`.

A spec can inform the interview but is optional.

## Design checks

Keep only the features, abstractions, configuration, tests and documentation the request requires. Each addition should meet a requirement or address a specific risk.

Identify failure modes, boundary inputs and unexpected states for each proposed user flow, script, process or integration.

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

This skill uses no module. Skip module selection and never run `get-enabled-modules.py`.

Never offer `sdd-grill-tech`, even with the Acme plugin installed.

`sdd-grill-tech` requires an Acme `domains/**/<initiative>/prd.md` with `status != draft`. This workflow never produces that file. A `spec_<slug>.md` in the current directory cannot satisfy the requirement.

Invoke [interview-for-decisions](../interview-for-decisions/SKILL.md) with the solution-design objective, seed, notes path and brief path below.

- Seed: use the approved spec if available. Otherwise use the conversation and any investigation documents, tickets or threads the user identifies. In both cases, inspect the affected code.

- Agenda: address every `**HOW:**` entry under the spec's `### Deferred to brainstorm-how` subsection. Earlier stages left these questions for this interview.
- Notes: `<scratchpad>/notes.md` throughout, in the scratchpad directory named in this session's system prompt.
- Brief: `<scratchpad>/brainstorm-how-brief.md`, composed once when interview-for-decisions returns.

Limit the interview to how the solution works, including architecture, approach, alternatives, risks, mitigations and failure modes.

Base every question on the user's conventions in `AGENTS.md`, skills and code. Never import outside conventions.

For consequential designs, use the [plan-standards](../plan-standards/SKILL.md) comparison during the interview before approval.

Compare at least two viable options, including the chosen one, or explain why only one is feasible.

If a workaround recurs, reconsider the boundaries that made it necessary. For large or contested designs, obtain independent competing proposals before comparing them with the user.

Record the context, actual options and trade-offs, accepted choice, rationale and consequences in the brief for the Technical Decisions appendix. Record which decisions remain open.

List technical failure scenarios and corner cases before drafting delivery criteria. Record risks, IDs and covered outcomes in the brief using the criterion groups in [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md).

Reuse the spec's IDs and coverage. Ask only about unresolved decisions that affect the design.

Ask what the system must do for the chosen approach to count as delivered. Write each delivery criterion as a plan DTAC (`#### DTAC-n`).

In a plan-only run, list user-visible failure scenarios and corner cases before drafting UTACs.

`brainstorm-why` defines the user criteria. Asking again after a spec would reopen a settled decision.

`to-plan` passes this brief to `plan-writer`.

### 2. Settle the agreed proof list

Use `proof-standards` to select the applicable proof rows.

Build the proof list from the Proofs tree of each spec UTAC and each DTAC agreed in step 1.

Use the spec's answers to the following questions. Ask once for any missing answers.

- Read the **final-user verification** from the UTAC Proofs trees. It describes what the end user observes that proves the delivery succeeded.

- For each missing item in the **proof list**, propose a specific artifact and describe what to look for in it.
  - Give its Planned Evidence Score out of 7, the planned method, and its Required Score from the applicable category in the proof catalog. Ask the user to confirm them.

- Read the **prod-check intent** from `Prod check after deploy: yes|no` in the spec's Executive Summary. If missing, ask regardless of risk tier.

Ask these in one ask-me call, recommended answer first. Ask the prod-check question only in this call, never again in the run.

Add each confirmed proof with its criterion and the prod-check answer to `<scratchpad>/brainstorm-how-brief.md`.

`to-plan` copies each proof to its criterion's Proofs tree and the answer to the plan's Executive Summary line `Prod check after deploy: yes|no`.

Reusing answers here and in `to-plan` spares the user a repeat decision.

`plan-writer` reads the brief because this skill writes no plan.

### 3. Offer `to-plan`

Use an ask-me call to offer the recommended choice first. Offer to write the plan with `to-plan` and always allow a free-text "something else" answer.

Do not run `to-plan` until the user picks it.

Skip `/clear` because `to-plan` needs this session's context alongside `notes.md` and the brief.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Do not load it. The steps above take precedence. Regenerate the diagram whenever the workflow changes.
