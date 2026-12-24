---
name: to-plan
description: "Turn already-held context into plan_[slug].md by dispatching plan-writer, then self-review it. USE when the user says 'write the plan' or 'to-plan', or brainstorm-how offers it. Interviews only to settle open questions; a spec is optional."
---

# To Plan

For `example Testable Acceptance Criteria`, show the [current template](../../formats/plan/assets/plan-template.md#testable-acceptance-criteria) and explain how the [TAC format](../../formats/tac.md) separates user and delivery criteria.

For other `example <section>` requests, show the [current template](../../formats/plan/assets/plan-template.md). Use the [finished plan](references/plan_2027-contract-merge.md) for content examples and label its entry syntax as legacy. Include the [task diagrams](references/contract-merge-dependency-diagrams.md) for Task Breakdown or the [PR rounds](references/contract-merge-pr-diagrams.md) for PR Breakdown.

For diagram examples alone, return the requested diagrams. Stop after showing examples without writing files or starting the authoring workflow.

Use existing context to produce `plan_<slug>.md`, review it, and offer `plan-to-issue-tracker`.

During the context interview, ask only about questions left open in the written plan. Never interview the user to gather new context.

Use [interview-for-decisions](../interview-for-decisions/SKILL.md) to record every question and reply, including preliminary choices. Retain the returned paths. Only the interviewer updates briefs and their pointers.

Use [plan format](../../formats/plan/FORMAT.md) for the document template and writing rules. Use [check-spec-and-plan](../check-spec-and-plan/SKILL.md) to review the written document.

## Skills to load

- Load `proof-standards` at step 3 for the proof catalog and the rules that apply across categories.

## Usage

`/to-plan` takes no arguments. The model can also invoke it after `brainstorm-how` without waiting for the user to type the command.

## Process

### 1. Ground from what already exists

Ask the writer and editors to follow [the source rules](../../formats/document-sources.md). Include the context needed to execute the plan even when the reader has no spec, notes or briefs.

Always give `plan-writer` both sources.

- The live session context.
- The technical findings in `<scratchpad>/notes.md`. Use the scratchpad directory named in this session's system prompt.

Include each of the following files if it exists.

- For `spec_<slug>.md`, run the [public document extractor](../../scripts/extract-public-document.py) first. Save stdout under the same filename in the scratchpad. Stop on failure.

  Use only that copy for HOW questions, proof choices, writers, reviewers and paired checks.
- Follow the returned paths or notes links to available [interview briefs](../../formats/interview-brief.md), normally `brainstorm-why-interview-brief.md` and `brainstorm-how-interview-brief.md` in the scratchpad.

**The spec is optional.** Produce a plan even if `spec_<slug>.md` is missing.

If the spec contains `**HOW:**` entries, use the decisions already recorded in the solution brief. Refer unresolved entries to [brainstorm-how](../brainstorm-how/SKILL.md). Keep them out of the plan interview.

If the conversation is summarized between `brainstorm-how` and `to-plan`, the scratchpad notes and briefs preserve the details.

**Never invent a section the sources cannot support.** Describe the gap under `## Open Questions` so the user can resolve it during the interview before review.

### 2. Settle the three rigor toggles

Use any review settings the user chose in this request or its follow-up. Before starting the writer, ask once about any remaining choices. Give the recommended answers first.

- **"Every line traces to an AC?"** sets `traces_to_ac`.
- **"Right-sized plan?"** sets `right_sized`.
- **"Qualitative pass?"** sets `qualitative_pass`, which defaults to yes.

Save the answers in `<scratchpad>/sdd_<session_id>.json` as booleans under those exact field names. Preserve all other fields.

Retain the replies in the private interview record. Keep review settings out of the public plan and committed files.

If `qualitative_pass` is false, skip only the qualitative checklist. Always run the mandatory reviewer checks. Withhold approval unless they pass.

Choose the document review settings here so the interview skills can run independently of the review mode.

### 3. Settle the agreed proof list

Use `proof-standards` to select the proof rows to cite.

Build the proof list from the Proofs section of each user criterion (UTAC) and delivery criterion (DTAC).

Reuse how the end user will verify success, the agreed proofs and the decision about checking production.

Look in the spec's Proofs sections and `Prod check after deploy` line or in the solution interview brief.

Ask once, only for details missing from both sources.

If neither source lists proofs, propose them and ask the user to confirm them in one ask-me call. Give the recommended answer first.

Ask how the end user will verify success and about `Prod check after deploy: yes|no` only when those answers are missing.

Pass the confirmed result to `plan-writer` in step 4. Use [acceptance criteria](../../formats/tac.md) to place each agreed proof under its criterion.

Put the production check decision on the opening metadata line `Prod check after deploy: yes|no`.

If a spec exists, ask how to verify each Testable Acceptance Criterion. Each `#### UTAC-n` entry in the spec represents one such criterion, or TAC.

- Use the ask-me tool to group up to 4 TACs per round.

- For each TAC, quote its title.
  - Name each proof artifact and what to look for. Give its Planned Evidence Score out of 7, method, and Required Score from the applicable catalog category.

  - Recommend an option first and flag any score below the Required Score.

- Always offer `not verified` and ask for the reason if the user selects it.

- Let the user choose which proofs to collect. Send each answer to `plan-writer` as a separate item under Proofs, including the reason for each `not verified` choice.
  - Record only planned and required scores in the plan.

The user decides whether each proof is worth its cost. Asking per TAC shows which criteria would ship with proof below the Required Score.

Reusing recorded answers saves the user from repeating decisions.

### 4. Dispatch `plan-writer`

Choose a short `<slug>` from the spec without asking the user. Use lowercase words joined by hyphens. Without a spec, use the original request in the briefs or session context.

`plan-writer` loads [task-breakdown](../task-breakdown/SKILL.md). Do not load it in this session.

Dispatch `agent(subAgent=plan-writer, title=Write the plan)` in the background and wait for it. Include the following inputs.

- Absolute paths to `notes.md` and each existing brief. The subagent has its own scratchpad directory.
- The slug.
- The path to the public spec copy, when one exists.
- Instructions to wrap the body of each section for scripts or agents in a `<details>` block collapsed by default. Leave its `##` heading outside the block.

This includes the combined `## Files to Create or Modify` list and any other section intended for scripts or the agent doing the work.

With headings outside the blocks, scripts can search for `## ` and readers can find every section in the outline.

**Never write the plan in this session.** Send a failed Mermaid render to mermaid-fixer. For every other edit, give `agent(subAgent=plan-editor, title=Apply plan edits)` the exact changes.

**A failed dispatch ends the run.** If dispatch fails or `plan_<slug>.md` is missing on disk when the agent returns, report the agent's error and stop.

Make no offers, including `plan-to-issue-tracker` or a retry. Never present a failed write as a finished plan.

Check the file on disk even if the agent says "done".

Check the plan against the [criterion groups](../../formats/tac.md#criterion-groups). Keep delivery titles visible.

Block approval for threats without mitigations. Flag any planned evidence score below the [category minimum](../proof-standards/SKILL.md). Keep both scores fixed during implementation.

Only [proof-review](../proof-review/SKILL.md) assigns actual scores after inspecting current evidence.

Challenge any unjustified `None` and any listed failure or edge case without coverage.

Check that each section for scripts or agents has its body inside a collapsed `<details>` block and its `##` heading outside. Have `plan-editor` fix each omission.

### 4. Interview the user on every open question

Give the plan's open entries to [interview-for-decisions](../interview-for-decisions/SKILL.md) in document-question mode.

For an external dependency, recommend a `[Clarify]` task. State the assumption that lets unaffected work proceed. Its tracker issue blocks only the dependent tasks.

Use the clarify-task format in [plan format](../../formats/plan/FORMAT.md). Before the interview, save the baseline copy and run the first checks in step 5.

After the interview, send `plan-editor` the complete Clarify heading, body, details and links from dependent tasks. Never put a Clarify task in a PR’s `**Tasks**:` list.

Include the returned decisions, rationale, cited sources and all failed checks in the same call.

One call lets the editor apply the answers and fix the failed checks without rereading the whole plan.

### 5. Self-review the plan once, with fresh eyes

Use the self-review operation of [check-spec-and-plan](../check-spec-and-plan/SKILL.md) for the gates below. Follow the Review loops rules in [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md) in every round.

Before the first gate run, copy the plan to the session scratchpad. The copy is the only baseline because `git diff` omits the untracked plan.

Run the automated checks with `/check-spec-and-plan validate <plan> [<spec>]`. Pass the spec path when one exists.

Run them before the step-4 interview and after each `plan-editor` call. Route any cap failure through the [milestone split format](../../formats/milestone-split.md) before ordinary fixes. Retain the originals locally. Before handoff, verify each pair has passed its checks and separate fresh spec and plan reviews.

Dispatch `plan-editor` once per round with every accepted finding and every current gate failure.

Allow at most 2 calls to fix gate failures. Count the interview call as the first. If any gates still fail after the second, report the failures and stop the step.

Treat exit 1 as a finding to fix. For exit 2 or `FAIL exit=2`, inspect the diagnostic.

Send ordinary plan defects such as unclosed fences or missing required sections to `plan-editor` and rerun the gates.

If the command, template or a dependency prevents the check from running, report it as unavailable. Neither a plan defect nor an unavailable check counts as a pass.

Then dispatch `agent(subAgent=plan-reviewer, effort=high, title=Fresh-eyes review of plan)` in the background. Supply the plan path, optional public spec path and available interview brief paths.

Always ask the reviewer to verify [source access and self-containment](../../formats/document-sources.md) from the plan alone before comparing it with the spec. Check copied anchors and task prerequisites.

Read `qualitative_pass` from `<scratchpad>/sdd_<session_id>.json`. The reviewer runs the qualitative checklist only when it is true. Always run the mandatory reviewer checks and withhold approval unless they pass.

Decide each finding yourself and dispatch `plan-editor` once with every finding you accept and all current gate failures.

After the last `plan-editor` batch, rerun the gates and run `diff -u <copy> <plan>`.

Dispatch `agent(subAgent=plan-reviewer, effort=high, title=Fresh-eyes review of plan edits)` in the background with that diff and the same source paths.

The reviewer judges only the changed lines and reads enough surrounding context to understand them.

Decide each new finding yourself. Send all accepted findings and current gate failures to `plan-editor` in one final call.

Report any remaining gate failures to the user. Do not run another review.

Fix confirmed defects so the user does not have to find them again. Decide each finding yourself to avoid asking the user to repeat that work.

Report every finding from both reviews in one block. Say which you applied or skipped and why.

List the checks each toggle disabled. Tell the user that no reviewer read the final batch of edits.

Review the full plan once. Then review only the editor's changes, once. After applying the findings from that review, run only the automated checks.

Require the fresh reviewer to check [decision-to-criterion coverage](../../formats/plan/references/plan-writing.md#testable-acceptance-criteria) against the recorded replies and spec.

Reviewing the diff can catch defects or gate failures that `plan-editor` introduced before the user reads the plan.

### 6. Offer `plan-to-issue-tracker`

Before handoff, pass the actual solution and follow-up brief paths to `plan-editor` for the [local interview record](../../formats/document-sources.md#local-interview-record). Skip this when no brief exists.

Verify each brief appears intact once. Compare the [public copy](../../scripts/extract-public-document.py) with the reviewed plan. Stop on any change to its content. Keep the local record out of publication.

Give the user the plan's path and offer `plan-to-issue-tracker`, which exports it to Linear, Jira or GitHub.

Always include a free-text "something else" option. Do not run the export in this session.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Do not load it during a run. The steps above take precedence. Regenerate the diagram whenever the workflow changes.
