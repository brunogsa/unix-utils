---
name: to-plan
description: "Turn already-held context into plan_[slug].md by dispatching plan-writer, then self-review it. USE when the user says 'write the plan' or 'to-plan', or brainstorm-how offers it. Interviews only to settle open questions; a spec is optional."
---

# To Plan

For `example <section>`, return the requested section from the [finished plan example](references/plan_2027-contract-merge.md). This lookup writes nothing and completes before the authoring workflow.

Use existing context to produce `plan_<slug>.md`, review it, and offer `plan-to-issue-tracker`.

Limit the context interview to open questions in the written plan. Never interview the user to build new context.
Write no findings of your own and append nothing to briefs or `notes.md`. Each skill must record its own findings.

Use [plan-standards](../plan-standards/SKILL.md) for the document template and writing rules. Use [check-spec-and-plan](../check-spec-and-plan/SKILL.md) to review the written document.

## Skills to load

- Load `proof-standards` at step 3 for the proof catalog and the rules that apply across categories.

## Usage

`/to-plan` takes no arguments. The model can also invoke it after `brainstorm-how` without waiting for the user to type the command.

## Process

### 1. Ground from what already exists

Always give `plan-writer` both sources.

- The live session context.
- The technical findings in `<scratchpad>/notes.md`. Use the scratchpad directory named in this session's system prompt.

Include each of the following files if it exists.

- `spec_<slug>.md`.
- `<scratchpad>/brainstorm-why-brief.md` and `<scratchpad>/brainstorm-how-brief.md`.

**The spec is optional.** Produce a plan even if `spec_<slug>.md` is missing.

The scratchpad notes and briefs preserve the context if the conversation compacts between `brainstorm-how` and `to-plan`.

**Never invent a section the sources cannot support.** Flag it in the plan's `## Open Questions` so the user can resolve it during the interview before review.

### 2. Settle the three rigor toggles

Use the choices from this invocation or its follow-up. Before dispatch, ask once about any unresolved toggles. Give the recommended answers first.

- **"Every line traces to an AC?"** sets `traces_to_ac`.
- **"Right-sized plan?"** sets `right_sized`.
- **"Qualitative pass?"** sets `qualitative_pass`, which defaults to yes.

Save the answers in `<scratchpad>/sdd_<session_id>.json` as booleans under those exact field names. Preserve all other fields.

Never write the answers into the plan or any committed file.

Setting `qualitative_pass` to false skips only the qualitative checklist. Always run the fail-closed judged checks.

Set the toggles here because they control document review. The interview skills do not need to know the self-review mode.

### 3. Settle the agreed proof list

Use `proof-standards` to select the proof rows to cite.

Build the proof list from the Proofs tree of each UTAC and each DTAC.
Reuse the final-user verification, proofs and production check decision recorded in the spec's Proofs trees and `Prod check after deploy` line or in `<scratchpad>/brainstorm-how-brief.md`.
Ask once, only for details missing from both sources.

If neither source lists proofs, propose them and ask the user to confirm them in one ask-me call. Give the recommended answer first.
Include final-user verification and `Prod check after deploy: yes|no` only for choices still missing.

Pass the confirmed result to `plan-writer` in step 4. Use [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md) to place each agreed proof under its criterion.
Put the production check decision on the Executive Summary's `Prod check after deploy: yes|no` line.

Then interview the user on how each Testable Acceptance Criterion (TAC, a `#### UTAC-n` entry in the spec) will be verified. Skip this when no spec exists.

- Use the ask-me tool to group up to 4 TACs per round.

- For each TAC, quote its title.
  - Name each proof artifact and what to look for. Give its Planned Evidence Score out of 7, method, and Required Score from the applicable catalog category.

  - Recommend an option first and flag any score below the Required Score.

- Always offer `not verified` and ask for the reason if the user selects it.

- The user decides what will and will not be done. Pass every answer, including each `not verified` reason, to `plan-writer` as Proofs-tree leaves.
  - Record only planned and required scores in the plan.

The user decides whether each proof is worth its cost. Asking per TAC shows which criteria would ship with proof below the Required Score.

Reusing recorded answers saves the user from repeating decisions.

### 4. Dispatch `plan-writer`

Derive a short kebab-case `<slug>` from the spec without asking the user. If there is no spec, use the original request in the briefs or session context.

`plan-writer` loads `task-breakdown` as [plan-standards](../plan-standards/SKILL.md) requires. Do not load it in this session.

Dispatch `agent(subAgent=plan-writer, title=Write the plan)` in the background and wait for it. Include the following inputs.

- Absolute paths to `notes.md` and each existing brief. The subagent has its own scratchpad directory.
- The slug.
- The spec's path, when one exists.
- Instructions to wrap each machine-facing section body in a `<details>` block collapsed by default. Leave its `##` heading outside the block.

Machine-facing sections include the derived `## Files to Create or Modify` union and any other section written for scripts or the executing agent.

Keeping headings outside the blocks lets scripts grep for `## ` and readers find every section in the outline.

**Never write the plan in this session.** Send a failed Mermaid render to mermaid-fixer. For every other edit, give `agent(subAgent=plan-editor, title=Apply plan edits)` the exact changes.

**A failed dispatch ends the run.** If dispatch fails or `plan_<slug>.md` is missing on disk when it returns, report the failure with the agent's error and stop.

Make no offers, including `plan-to-issue-tracker` or a retry. Never present a failed write as a finished plan.

Check the file on disk even if the agent says "done".

Check the plan against the template. Happy Path, Failure Scenarios and Corner Cases must each appear once, in that order.
Challenge any unjustified `None` and any listed failure or edge case without coverage.
Check that every machine-facing section body sits inside a collapsed `<details>` block with its `##` heading outside it. Have `plan-editor` fix each omission.

### 4. Interview the user on every open question

Give the plan's open entries to [interview-for-decisions](../interview-for-decisions/SKILL.md) in document-question mode.
For an external dependency, recommend a `[Clarify]` task with the premise that lets unaffected work proceed. Its tracker issue blocks only the dependent tasks.

Use the clarify-task format in [plan-standards](../plan-standards/SKILL.md). Before the interview, save the baseline copy and run the first checks in step 5.
After the interview, send `plan-editor` the complete appendix Task Breakdown entry, its PR `[Task N]` link and dependency bullets.
Include the returned decisions, rationale, cited sources and all failed checks in the same call.

One call lets the editor apply the answers and fix the failed checks without rereading the whole plan.

### 5. Self-review the plan once, with fresh eyes

Use the self-review operation of [check-spec-and-plan](../check-spec-and-plan/SKILL.md) for the gates below. Every round here follows the Review loops rules in [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).

Before the first gate run, copy the plan to the session scratchpad. The copy is the only baseline because `git diff` omits the untracked plan.

Run the deterministic gates with `/check-spec-and-plan validate <plan> [<spec>]`. Pass the spec path when one exists.
Run them before the step-4 interview and include all failures in the interview's `plan-editor` call. Rerun the same gates after every `plan-editor` call in this step.

Dispatch `plan-editor` once per round with every accepted finding and every current gate failure.

Run at most 2 gate-fix calls, counting the interview call as the first. If any gates still fail after the second, report the failures to the user and stop the step.

Treat exit 1 as a finding to fix. For exit 2 or `FAIL exit=2`, inspect the diagnostic.
Send plan defects such as unclosed fences or missing required sections to `plan-editor` and rerun the gates.
Report the gate as unavailable for invocation, template or dependency errors. Neither outcome passes the gate.

Then dispatch `agent(subAgent=plan-reviewer, effort=high, title=Fresh-eyes review of plan)` in the background. Supply only the plan path and the spec path if one exists.

Read `qualitative_pass` back from `<scratchpad>/sdd_<session_id>.json`. The reviewer runs the qualitative checklist only when it is true and always runs the fail-closed judged checks.

Decide each finding yourself and dispatch `plan-editor` once with every finding you accept and all current gate failures.

After the last `plan-editor` batch and its gate rerun, run `diff -u <copy> <plan>`.
Dispatch `agent(subAgent=plan-reviewer, effort=high, title=Fresh-eyes review of plan edits)` in the background with that diff and the plan path.
The reviewer judges only the changed lines and reads enough surrounding context to understand them.

Decide each new finding yourself. Send all accepted findings and current gate failures to `plan-editor` in one final call.
Report any remaining gate failures to the user. Do not run another review.

Deferring confirmed defects leaves them for the user to find. Asking the user to decide each finding repeats a judgment this session can make.

Report every finding from both reviews in one block. Say which you applied or skipped and why.
Name each check skipped by toggle and tell the user that no reviewer read the final batch of edits.

Run the full review once per plan. Run the post-apply review once on the editor's diff only. After applying its findings, run only the gates.

This session knows the context and may fill gaps in the plan from memory. A fresh reviewer can spot those gaps.

The post-apply review can catch a gate failure or defect introduced by `plan-editor` before the user reads the plan.

### 6. Offer `plan-to-issue-tracker`

Give the user the plan's path and offer `plan-to-issue-tracker`, which exports it to Linear, Jira or GitHub.
Always include a free-text "something else" option. Do not run the export in this session.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Do not load it during a run. The steps above take precedence. Regenerate the diagram whenever the workflow changes.
