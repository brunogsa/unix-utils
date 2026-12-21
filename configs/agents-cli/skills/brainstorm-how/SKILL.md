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

Keep only features, abstractions, configuration, tests and documentation needed for the request. Every addition should serve a requirement or address a concrete risk.

For each proposed user flow, script, process or integration, identify failure modes, boundary inputs and unexpected states. Define the response and recovery path before committing to the design.

## Skills to load

- `proof-standards`, for the proof catalog and its cross-cutting rules, at step 2.

## Usage

`/brainstorm-how` takes no arguments. Start only once the problem is settled.

Prefer an approved `spec_<slug>.md` in the current working directory.

Resolve it before step 1:

- **Exactly one `spec_*.md`** → use it, printing the resolved path.
- **Several**. Use the spec named in the invocation. Otherwise, number the options and ask the user to choose in an ask-me call (the glossary's "ask me").
- **None**. Use the settled problem from the conversation and any investigation documents, tickets or threads the user identifies.
  - If the why/what is genuinely still open, say so and suggest `brainstorm-why` instead of interviewing on it.

## Process

Add one `[Reminder]` tasklist entry per step below, as [tasklist](../tasklist/SKILL.md) specifies. Creating the entries does not authorize starting a step early.

### 1. Run the interview

This skill uses no module. Skip module selection and never run `get-enabled-modules.py`.

Never offer `sdd-grill-tech`, even with the Acme plugin installed.

`sdd-grill-tech` requires an Acme `domains/**/<initiative>/prd.md` with `status != draft`. This workflow never produces that file. A `spec_<slug>.md` in the current directory cannot satisfy the requirement.

Invoke [interview-for-decisions](../interview-for-decisions/SKILL.md) with the solution-design objective, seed, notes path and brief path below.

- Seed: the approved spec when one exists, otherwise the settled-problem sources (conversation and user-pointed investigation docs, tickets, threads), plus your own codebase read of where the change lands.
- Agenda: every `**HOW:**` entry under the spec's `### Deferred to brainstorm-how` subsection, each one a how-question earlier stages left for this interview to settle.
- Notes: `<scratchpad>/notes.md` throughout, in the scratchpad directory named in this session's system prompt.
- Brief: `<scratchpad>/brainstorm-how-brief.md`, composed once when interview-for-decisions returns.

Limit the interview to how the solution works, including architecture, approach, alternatives, risks, mitigations and failure modes.
Base every question on the user's conventions in `AGENTS.md`, skills and code. Never import outside conventions.

For consequential designs, use the [plan-standards](../plan-standards/SKILL.md) comparison during the interview before approval.
Compare at least two viable options, including the chosen one, or explain why only one is feasible.

Revisit recurring workarounds as evidence that existing boundaries deserve reconsideration. For large or contested designs, obtain independent competing proposals before comparing them with the user.

Record the context, actual options and trade-offs, accepted choice, rationale and consequences in the brief for the Technical Decisions appendix. Record which decisions remain open.

List technical failure scenarios and corner cases before drafting delivery criteria. Record risks, IDs and covered outcomes in the brief using the [spec-standards](../spec-standards/SKILL.md) criterion groups.
Reuse the spec's IDs and coverage. Ask only about unresolved decisions that affect the design.

Ask what the system must do for the chosen approach to count as delivered. Write each delivery criterion as a plan DTAC (`#### DTAC-n`).
In a plan-only run, list user-visible failure scenarios and corner cases before drafting UTACs.

`brainstorm-why` defines the user criteria. Asking again after a spec would reopen a settled decision.

`to-plan` passes this brief to `plan-writer`.

### 2. Settle the agreed proof list

Use `proof-standards` to select the applicable proof rows.

Build the proof list from the Proofs tree of each spec UTAC and each DTAC agreed in step 1.
Use the spec's answers to the following questions. Ask once for any missing answers.

- **The final-user verification:** what the end user observes that proves the delivery succeeded, read from the UTAC Proofs trees.

- **The proof list:** propose each missing item as a concrete artifact and what to look for in it.
  - Give its Planned Evidence Score out of 7, the planned method, and its Required Score from the applicable category in the proof catalog. Ask the user to confirm them.

- **The prod-check intent:** `Prod check after deploy: yes|no`, read from the spec's Executive Summary line when present, else asked on every tier.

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
