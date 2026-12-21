---
name: to-spec
description: "Turn an already-held interview into spec_[slug].md by dispatching spec-writer, then self-review it. USE when the user says 'write the spec' or 'to-spec', or brainstorm-why offers it. Interviews only to settle open questions; never for plans or code."
---

# To Spec

For `example <section>`, return the requested section from the [finished spec example](references/spec_proj-791-2027-contract-merge.md). This lookup writes nothing and completes before the authoring workflow.

Write `spec_<slug>.md` from context that already exists, self-review it, and offer `brainstorm-how`.

Use existing context. Do not interview the user to gather more. Ask about missing end-user proof before drafting, then settle the open questions in the written spec.

Write no findings and append nothing to any brief or to `notes.md`. Each skill must save its own findings so `to-spec` never has to reconstruct them.

Use [spec-standards](../spec-standards/SKILL.md) for the document template and writing rules. Use [check-spec-and-plan](../check-spec-and-plan/SKILL.md) to review the written document.

## Usage

`/to-spec` takes no arguments. The model can also invoke it after `brainstorm-why` without waiting for the user to type the command.

## Skills to load

- Load `proof-standards` before asking the success question so the answer names proof the end user can observe.

## Process

### 1. Ground from what already exists

Read only these three sources.

- The live session context.
- `<scratchpad>/notes.md`, in the harness scratchpad directory named in this session's own system prompt.
- `<scratchpad>/brainstorm-why-brief.md`, which carries the verbatim original request, every finding with its `file:line` evidence, and every decision with the alternatives it discarded.

`brainstorm-why` saves its findings here, including any `sdd:sdd-grill` output. There is no need to repeat that work.

**No brief at that path means stop.** Tell the user `brainstorm-why` has not run, and offer it. Never reconstruct the brief from the conversation, since that is building context.

**Dispatch even if the `sdd-grill` section is missing or empty.** `brainstorm-why` runs `sdd-grill` only on request. Never ask the user to supply its output.

If neither the brief nor the invocation says how the end user can verify success, ask in step 2 before dispatch.

A "tests pass" answer is valid only for a refactor. For any other delivery, re-ask once, then pass the question to `spec-writer` as an open question.

Ask `spec-writer` to add the answer as leaves in the Proofs trees of the relevant criteria. The spec has no separate verification section.

Leave deferred HOW items to `spec-writer`. It puts each one under `### Deferred to brainstorm-how` as a `**HOW:**` entry.

### 2. Settle the rigor toggle

Before dispatch, use one ask-me call for the unresolved rigor choice and any remaining end-user verification question. Put recommended answers first.

- **"Qualitative pass?"** sets `qualitative_pass`, which defaults to yes.

Persist the answer to `<scratchpad>/sdd_<session_id>.json` as a boolean under exactly that field name, keeping any other field already in the file.

Ask again on each run. Never write the answer into the spec or any committed file.

A no on `qualitative_pass` skips only the qualitative checklist. The fail-closed judged checks always run.

Ask here because the toggle controls document review. Interview skills need no information about the review mode.

### 3. Dispatch `spec-writer`

Derive a short kebab-case `<slug>` from the brief's original request yourself, without asking the user.

Dispatch `agent(subAgent=spec-writer, title=Write the spec)` in the background and wait for it. Pass it:

- The absolute path to `brainstorm-why-brief.md` in this session's scratchpad, since a dispatched subagent gets its own different scratchpad directory.
- The slug.
- The absolute path to this session's `notes.md`, when one exists, since the subagent cannot find it in its own scratchpad directory.

**This session never writes the spec itself.** Every later edit goes through `agent(subAgent=spec-editor, title=Apply spec edits)` carrying the exact changes.

**A failed dispatch ends the run.** When the dispatch errors, or returns and `spec_<slug>.md` does not exist on disk, report the failure with the agent's error and stop.

Offer no next step or retry, including `brainstorm-how`. Never present a failed write as a finished spec.

Check the file on disk, never the agent's "done" message alone.

### 4. Interview the user on every open question

Give the spec's open entries to [interview-for-decisions](../interview-for-decisions/SKILL.md) in document-question mode. Exclude every entry under `### Deferred to brainstorm-how` because those design choices belong to the next interview.

For an external dependency, recommend keeping the linked question open with the premise the spec proceeds on.

Before the interview, save the baseline copy and run the first checks in step 5. Send `spec-editor` the decisions, rationale, cited sources and gate failures in one call.

A separate call for the answers would make the editor read the whole spec twice.

### 5. Self-review the spec once, with fresh eyes

Use the self-review operation of [check-spec-and-plan](../check-spec-and-plan/SKILL.md) for the gates below. Every round here follows the Review loops rules in [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).

Copy the spec to the session scratchpad before the first gate run. The copy is the only baseline because `git diff` omits the untracked spec.

Run `/check-spec-and-plan validate --spec-only <spec>` before the step-4 interview. Include any failures in the interview's `spec-editor` call. Repeat the checks after every `spec-editor` call in this step.

Send all accepted findings and current gate failures to `spec-editor` in one call per round.

Allow at most 2 gate-fix calls, counting the interview call as the first. If any failures remain after the second, report them and stop the step.
Section limits and the criterion cap qualify for the single reorganization pass below.

Treat exit 1 as a finding to fix. For exit 2 or a `FAIL exit=2` line, inspect the diagnostic.
Send a malformed spec, including one with an unclosed fence, to the appropriate editor and revalidate.
Report usage errors, missing dependencies or unavailable templates as gate failures and keep the spec ungated.

**A spec over its section limits, or holding more than 64 user criteria, gets one reorganize pass.** Dispatch `spec-editor` exactly once to reorganize it within the limits the template carries.

Tell the editor to rank each list by usefulness before trimming it. Keep the most useful items regardless of when the author wrote them.

If the rerun still fails a section limit or the criterion cap, stop the step. Propose independently shippable specs and explain their dependencies.
Recommend shipping the highest-value scope first while respecting those dependencies. Ask the user before splitting.

A second pass would cut content the user approved. Only the user can decide whether to split the work.

Then dispatch `agent(subAgent=spec-reviewer, effort=high, title=Fresh-eyes review of spec)` in the background, pointed at the spec file alone, with four jobs:

- Always ask **"How would this break?"** Use the boundary and failure-category checklists to challenge omissions and unjustified `None` entries.

  Check Happy Path, Failure Scenarios and Corner Cases in template order. Require coverage or an explicit N/A reason for every listed failure and edge case.

- Always check that every Goal meets the SMART standard. It must be specific, measurable, achievable, relevant and time-bound. The limits gate skips this check.

- Always check EARS titles against [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md). Each `#### UTAC-n:` title must use a fitting EARS pattern, name a concrete system and summarize the entire body.

- Read `qualitative_pass` from `<scratchpad>/sdd_<session_id>.json`. Only when true, check for placeholders, contradictions, ambiguity, completeness and ease of human review. Exclude PR-size, plan-contradiction and Scope.

Decide each finding yourself and dispatch `spec-editor` once with every finding you accept plus the current gate misses.

After that batch and its gate re-run, run `diff -u <copy> <spec>`.
Dispatch `agent(subAgent=spec-reviewer, effort=high, title=Fresh-eyes review of spec edits)` in the background with the diff and spec path.
The reviewer judges only the changed lines, with enough context to understand them.

Decide each finding yourself. Send every accepted finding and current gate failure to `spec-editor` in one final call. Report any remaining gate failures to the user.

Apply confirmed fixes now so the user need not judge those findings again or review a spec with known defects.

Report all findings from both reviews in one block. For each, say whether you applied or skipped it and why.
Name any checks the toggle disabled and disclose that no reviewer read the final batch of edits.

Run the full review once per spec and the post-apply review once on the editor's diff. Run the gates after the final batch without another review.

The interview can make this session fill in missing details from memory. A fresh reviewer sees only what the spec explains.

The post-apply review checks for defects or gate failures the editor introduced before the user reads the spec.

### 6. Offer `brainstorm-how`

Give the user the spec's path and offer `brainstorm-how`. Do not run it in this session.

## Flowchart (human-facing)

Skip the [flowchart](assets/flowchart.md) during a run. It helps human readers follow the steps above, which take precedence. Regenerate it whenever the flow changes.
