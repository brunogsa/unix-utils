---
name: to-plan
description: "Turn already-held context into plan_[slug].md by dispatching plan-writer, then self-review it. USE when the user says 'write the plan' or 'to-plan', or brainstorm-how offers it. Interviews only to settle open questions; a spec is optional."
---

# To Plan

For `example <section>`, return the requested section from the [finished plan example](references/plan_2027-contract-merge.md). This lookup writes nothing and completes before the authoring workflow.

Write `plan_<slug>.md` from context that already exists, self-review it, and offer `plan-to-issue-tracker`.

This skill consumes context and never builds it.

It builds no context through an interview - it asks only to settle the written plan's open questions - writes no findings of its own, and appends nothing to any brief or to `notes.md`.

Why: the skill that produced a finding owns persisting it, so a `to-plan` that had to append would be repairing an upstream skill's omission.

Use [plan-standards](../plan-standards/SKILL.md) for the document template and writing rules. Use [check-spec-and-plan](../check-spec-and-plan/SKILL.md) to review the written document.

## Skills to load

- `proof-standards`, for the proof catalog and its cross-cutting rules, at step 3.

## Usage

`/to-plan` - no arguments. It is model-invoked too, so a session that just finished `brainstorm-how` can reach it without the user typing the command.

## Process

### 1. Ground from what already exists

Always ground `plan-writer` in both of these:

- The live session context.
- `<scratchpad>/notes.md`, in the harness scratchpad directory named in this session's own system prompt, which carries the technical findings.

Add each of these on top, only where it exists:

- `spec_<slug>.md`.
- `<scratchpad>/brainstorm-why-brief.md` and `<scratchpad>/brainstorm-how-brief.md`.

**A spec is a bonus, never a precondition.** `to-plan` runs and produces a plan with no `spec_<slug>.md` present at all.

Why: a compaction between `brainstorm-how` and `to-plan` must lose nothing, and the scratchpad notes plus the briefs survive it where the conversation does not.

**A section these sources cannot ground is flagged, never invented.** Put it in the plan's `## Open Questions`, where the interview step settles it with the user before the review.

### 2. Settle the three rigor toggles

Use choices supplied for this run. Before dispatch, ask once for any unresolved toggles, recommended answers first:

- **"Every line traces to an AC?"** - `traces_to_ac`.
- **"Right-sized plan?"** - `right_sized`.
- **"Qualitative pass?"** - `qualitative_pass`, default yes.

Persist the answers to `<scratchpad>/sdd_<session_id>.json` as booleans under exactly those three field names, keeping any other field already in the file.

Resolve them from the current invocation or its follow-up, and never write them into the plan or any committed file.

A no on `qualitative_pass` drops the qualitative checklist and nothing else; the fail-closed judged checks run regardless.

Why ask here: the toggles gate the document, not the interview, so the interview skills never need to know about self-review mode.

### 3. Settle the agreed proof list

Use `proof-standards` to select the proof rows to cite.

Build the proof list from the Proofs tree of every criterion, each UTAC and each DTAC. Reuse the final-user verification, those proofs and the prod-check intent from the spec's Proofs trees and `Prod check after deploy` line or from `<scratchpad>/brainstorm-how-brief.md`, and ask only for what neither records, once.

With no recorded proof list, propose items yourself, each citing the closest catalog row by its delivery-type name, and ask the user to confirm them in one ask-me call, recommended answer first. Include final-user verification and `Prod check after deploy: yes|no` in that call only for the choices still missing.

Pass the confirmed result to `plan-writer` in step 4, to land each agreed proof as a leaf in its criterion's Proofs tree and the prod-check answer in the Executive Summary's `Prod check after deploy: yes|no` line.

Then interview the user on how each Testable Acceptance Criterion (TAC, a `### UTAC-n` entry in the spec) will be verified. Skip this when no spec exists.

- Ask with the ask-me tool, one bundled round per up to 4 TACs.

- For each TAC, quote its title and suggest a level from the `proof-standards` proof scale with its proof artifact, recommended option first.

- Always offer `not verified`, which asks the user for the reason.

- The user decides what will and will not be done. Pass every answer, including each `not verified` reason, to `plan-writer` as Proofs-tree leaves.

In the same ask-me call as the first TAC round, ask the TDD mode, recommending `bottom-up` until the A/B eval decides:

- **`bottom-up`** - each task runs the three-step chain, layers innermost first.

- **`top-down`** - each TAC opens with a RED black-box e2e test, then layers go RED then GREEN from the entry point inward, and the e2e goes green only at PR end.

Pass the answer to `plan-writer`, which records it as the plan's `tdd-mode:` line and, for top-down, infers each slice's layers.

Why ask per TAC: the user owns the cost of each proof, and a level picked silently hides which criteria ship with weak proof.

Why once: a question already answered upstream makes the user repeat a decision they already gave.

### 4. Dispatch `plan-writer`

Derive a short kebab-case `<slug>` from the spec when one exists, else from the original request in the briefs or session context, without asking the user.

`plan-writer` loads `task-breakdown` over the work, under the [plan-standards](../plan-standards/SKILL.md) contract; this session does not load it.

Dispatch `agent(subAgent=plan-writer, title=Write the plan)` in the background and wait for it. Pass it:

- The absolute path to `notes.md` and to each existing brief, since a dispatched subagent gets its own different scratchpad directory.
- The slug.
- The spec's path, when one exists.
- An instruction to wrap the body of every machine-facing section the human will not read in a `<details>` block collapsed by default, with the `##` heading left outside the block.

Machine-facing means the derived `## Files to Create or Modify` union and any other section written for scripts or the executing agent.

Why the heading stays outside: a script grepping `## ` and a reader's outline both still find every section.

**This session never writes the plan itself.** A failed Mermaid render goes to mermaid-fixer. Every other later edit goes through `agent(subAgent=plan-editor, title=Apply plan edits)` carrying the exact changes.

**A failed dispatch ends the run.** When the dispatch errors, or returns and `plan_<slug>.md` does not exist on disk, report the failure with the agent's error and stop.

Offer nothing, not `plan-to-issue-tracker` and not a retry, and never present the failed write as a finished plan.

Check the file on disk, never the agent's "done" message alone.

Then check the written plan: every machine-facing section body sits inside a collapsed `<details>` block with its `##` heading outside it, fixing each miss through `plan-editor`.

### 4. Interview the user on every open question

Give the plan’s open entries to [interview-for-decisions](../interview-for-decisions/SKILL.md) in document-question mode. For an external dependency, recommend a `[Clarify]` task with the premise that lets unaffected work proceed. Its tracker issue blocks only the dependent tasks.

Get the clarify-task shape from [plan-standards](../plan-standards/SKILL.md). Before this interview, make the first gate run of step 5, baseline copy included. Then send the complete appendix Task Breakdown entry, its PR `[Task N]` link and dependency bullets to `plan-editor` alongside the returned decisions, rationale and cited sources, in one call together with those gate misses.

Why one call: a separate editor run for the answers re-reads the whole plan for work the gate-fix call could carry.

### 5. Self-review the plan once, with fresh eyes

Use the self-review operation of [check-spec-and-plan](../check-spec-and-plan/SKILL.md) for the gates below. Every round here follows the Review loops rules in [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).

Before the first gate run, copy the plan file to the session scratchpad. The plan is untracked in git, so `git diff` shows nothing, and the copy is the only baseline.

Run the deterministic gates with `/check-spec-and-plan validate <plan> [<spec>]`, passing the spec path when one exists. The first run happens before the step-4 interview, and its misses ride in the interview's `plan-editor` call. Re-run the same gates after every `plan-editor` call in this step.

Every `plan-editor` call carries all the work of its round in one dispatch: the accepted findings plus every current gate miss, never one call per finding or per miss.

Run at most 2 gate-fix calls, counting the interview call as the first. When gates still miss after the second, report the remaining misses to the user and stop the step.

A runner exit of 1 is a finding to fix. For exit 2 or `FAIL exit=2`, inspect the diagnostic. Route a reported plan-content defect such as an unclosed fence or missing required section to `plan-editor` and rerun the gates. Report invocation, template and dependency errors as unavailable. Neither outcome passes the gate.

Then dispatch `agent(subAgent=plan-reviewer, effort=high, title=Fresh-eyes review of plan)` in the background, pointed at the plan file alone (plus the spec path when one exists).

Its qualitative leg runs only when `qualitative_pass` is true, read back from `<scratchpad>/sdd_<session_id>.json`; its fail-closed judged checks run regardless.

Decide each finding yourself and dispatch `plan-editor` once with every finding you accept plus the current gate misses.

After the last `plan-editor` batch and its gate re-run, run `diff -u <copy> <plan>` and dispatch `agent(subAgent=plan-reviewer, effort=high, title=Fresh-eyes review of plan edits)` in the background, pointed at that diff and the plan path. It judges only the changed lines, plus enough context to read them.

Decide each of that review's findings yourself, the same way, and dispatch one last `plan-editor` call with every one you accept plus the current gate misses. Report any gate miss left after it to the user. No review follows that batch, so there is no loop.

Why apply them now: a confirmed defect left for a later step reaches the human unfixed, and asking the user what to do with the findings hands back a judgment this session already holds.

Report every finding to the user in one block, applied or skipped with the reason, naming any check skipped by toggle. Include the post-apply review's findings in that same block, each applied or skipped with the reason, and say that no review read the last batch's edits.

The full review runs once per plan, never twice over the same text. The post-apply review reads only the editor's diff and runs once. The batch that applies its findings gets the gates, never another review.

Why fresh eyes: this session never wrote the plan, but it holds the context and would read the plan as complete from memory.

Why the post-apply review: a `plan-editor` applying findings can break a gate or add a defect, and nothing downstream reads the plan again before the human does.

### 6. Offer `plan-to-issue-tracker`

Give the user the plan's path and offer `plan-to-issue-tracker`, which exports it to Linear, Jira or GitHub, with a free-text "something else" option always open. Do not run it in this session.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
