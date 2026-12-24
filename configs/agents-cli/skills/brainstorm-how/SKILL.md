---
name: brainstorm-how
description: "Use on 'brainstorm how', 'brainstorm the HOW' or 'how should we fix/build this' for a settled problem. Interview on architecture, alternatives and risks, save a local solution brief and offer to-plan. Exclude why/what, code and review."
---

# Brainstorm How

Interview the user about architecture, approach and risks. Pass the agreed design to `to-plan`.

Do not write a plan or dispatch a writer, editor or reviewer agent.

Leave the working tree unchanged.

Start with the agreed problem. Do not reopen decisions made in `brainstorm-why`.

For a small change, an investigation document, ticket or thread can establish what to change and why. In that case, you can skip `brainstorm-why` and `to-spec`.

A spec can inform the interview but is optional.

## Skills to load

- Use [design-checks](../design-checks/SKILL.md) to settle scope, failure handling and recovery before agreeing on a design.

- Load `proof-standards` at step 2 for the proof catalog and the rules that apply across categories.

## Usage

`/brainstorm-how` takes no arguments. Start only once the problem is settled.

Prefer an approved `spec_<slug>.md` in the current working directory.

Choose the source before step 1. Use [interview-for-decisions](../interview-for-decisions/SKILL.md) from the first question, including spec selection. Keep one [solution brief](../../formats/interview-brief.md#solution-brief) through proof confirmation and the plan offer.

- **Exactly one `spec_*.md`**. Use it and print the resolved path.
- **Several**. Use the spec named in the invocation. Otherwise, number the options and ask the user to choose with the [client question tool](../personal-environment/SKILL.md).
- **None**. Use the settled problem from the conversation and any investigation documents, tickets or threads the user identifies.
  - If the problem or its purpose remains open, say so and suggest `brainstorm-why`. Do not interview the user about it here.

## Process

Use [tasklist](../tasklist/SKILL.md) to add one `[Reminder]` per step below. Creating a reminder does not authorize starting the step early.

### 1. Run the interview

For a selected spec, use only the [public document extractor's](../../scripts/extract-public-document.py) output throughout the interview. Stop on failure. Pass the original path to the next workflow.

Start or continue the interview with the selected source and what you learned by inspecting the affected code.

Address every `**HOW:**` entry in the spec, regardless of heading. Earlier stages deferred these questions to this interview.

Limit the interview to how the solution works, including architecture, approach, alternatives, risks, mitigations and failure modes.

Base every question on the user's conventions in `AGENTS.md`, skills and code. Never import outside conventions.

Before approval, compare at least two viable options for each consequential choice, including the chosen one. Explain any lack of alternatives.

Use the [design comparison](../../formats/plan/references/plan-writing.md#design-comparison) to record the result.

Sketch the proposed types and signatures. Trace one operation across modules. Check for one owner per piece of state and one implementation path per operation. Compare what callers need to know and recommend an option.

For each option, trace raw inputs from adapters to typed interfaces. Identify where validation, type narrowing and error translation occur. Ask which boundary each check protects. Avoid rechecking trusted data.

Keep framework types outside domain logic. Keep I/O adapters small. Ask whether each business rule can run without I/O.

Adapted from [architect](https://github.com/cursor/plugins/blob/main/pstack/skills/architect/SKILL.md) and [principle-boundary-discipline](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-boundary-discipline/SKILL.md).

If a workaround recurs, reconsider the boundaries that made it necessary. For large or contested designs, obtain independent competing proposals before comparing them with the user.

For the Technical Decisions appendix, record the context, options and trade-offs in the brief. Explain what you chose, why, what follows from that choice and what remains undecided.

Before drafting delivery criteria, use the `test-standards` checklist to find common failures and corner cases. Add those specific to the design.

Record risks, IDs and covered outcomes in the brief using the criterion groups in [acceptance criteria](../../formats/tac.md).

Reuse the spec's IDs and coverage. Ask only about unresolved decisions that affect the design.

Ask what the system must do to show that the chosen approach works. Use the [plan DTAC format](../../formats/tac.md) for each delivery criterion.

Without a spec, use the same checklist and walk through the user’s workflow. List observable failures and corner cases before drafting testable acceptance criteria for users (UTACs).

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

In the active solution brief, pair each confirmed proof with its criterion. Record what the end user can verify and the user's answer about checking production.

`to-plan` copies each proof to its criterion's Proofs tree. It records the answer on the `Prod check after deploy: yes|no` line in the plan's Executive Summary.

Reusing answers here and in `to-plan` spares the user a repeat decision.

`plan-writer` reads the brief because this skill writes no plan.

### 3. Offer `to-plan`

Use one ask-me call to offer `to-plan` to write the plan. Put the recommended choice first and always allow a free-text "something else" answer.

Once the interviewer records the choice and returns the brief path, run [to-plan](../to-plan/SKILL.md) only if the user picked it. Pass that exact path and the approved spec when available.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Do not load it. The steps above take precedence. Regenerate the diagram whenever the workflow changes.
