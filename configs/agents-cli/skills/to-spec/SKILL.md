---
name: to-spec
description: "Turn an already-held interview into spec_[slug].md by dispatching spec-writer, then self-review it. USE when the user says 'write the spec' or 'to-spec', or brainstorm-why offers it. Interviews only to settle open questions; never for plans or code."
---

# To Spec

For `example <section>`, return the requested section from the [finished spec example](references/spec_proj-791-2027-contract-merge.md). Stop before the authoring workflow without writing any files.

Use the information you already have to write `spec_<slug>.md`, review it and offer `brainstorm-how`.

Do not interview the user to gather more context. Ask about missing end-user proof before drafting, then settle open questions in the written spec.

Use [interview-for-decisions](../interview-for-decisions/SKILL.md) to record every question and reply, including preliminary choices. Retain the returned paths. Only the interviewer updates briefs and their pointers.

Use the [spec format](../../formats/spec/FORMAT.md) and its template. For title patterns, see [EARS](https://alistairmavin.com/ears/). Use [check-spec-and-plan](../check-spec-and-plan/SKILL.md) to review the written document.

## Usage

`/to-spec` takes no arguments. The model can also invoke it after `brainstorm-why` without waiting for the user to type the command.

## Skills to load

- Load `proof-standards` before asking the success question so the answer names proof the end user can observe.

## Process

### 1. Ground from what already exists

Read only these three sources.

- The live session context.
- `<scratchpad>/notes.md` in the scratchpad directory named in this session's system prompt.
- Follow the returned path or the link in notes to the [problem brief](../../formats/interview-brief.md#problem-brief), normally `<scratchpad>/brainstorm-why-interview-brief.md`.

**Stop if the brief is missing.** Tell the user `brainstorm-why` has not run and offer to run it. Never reconstruct the brief from the conversation.

If neither the brief nor the invocation says how the end user can verify success, ask in step 2 before dispatch.

Accept "tests pass" only for a refactor. Otherwise, ask once more what the end user can observe. If still unanswered, pass the question to `spec-writer` as an open question.

Propose observable checks with the closest examples from [proof standards](../proof-standards/SKILL.md). Reuse agreed checks. Let the user revise and confirm new ones in step 2.

Ask `spec-writer` to record the confirmed evidence under each relevant criterion's Proofs. Keep unresolved items open.

Keep agreed scores fixed during implementation. Only [proof-review](../proof-review/SKILL.md) assigns actual scores after inspecting current evidence.

Leave deferred HOW items to `spec-writer`. It puts each one under `### Deferred design questions` as a `**HOW:**` entry. Only `brainstorm-how` may offer to settle them.

### 2. Settle the rigor toggle

Before starting the writer, use one ask-me call for the unresolved review setting and any remaining question about how the end user verifies success. Put recommended answers first.

- **"Qualitative pass?"** sets `qualitative_pass`, which defaults to yes.

Save the answer as a boolean in `<scratchpad>/sdd_<session_id>.json` under that exact field name. Preserve all other fields.

Ask again on each run. Retain the reply in the private interview record. Keep review settings out of the public spec and committed files.

If `qualitative_pass` is false, skip only the qualitative checklist. Always run the mandatory reviewer checks. Withhold approval unless they pass.

Ask here because the toggle controls document review. Interview skills need no information about the review mode.

### 3. Dispatch `spec-writer`

Choose a short `<slug>` from the original request in the brief without asking the user. Use lowercase words joined by hyphens.

Ask the writer and editors to apply [the source rules](../../formats/document-sources.md). Briefs and scratchpad notes are inputs. Include necessary findings in the spec itself.

Dispatch `agent(subAgent=spec-writer, title=Write the spec)` in the background and wait for it. The subagent uses a separate scratchpad, so pass these inputs.

- The actual absolute path to the problem interview brief.
- The step 2 brief path, including any confirmed proof choices or unresolved questions.
- The slug.
- The absolute path to this session's `notes.md`, if it exists.

**Never write the spec in this session.** Send every later edit to `agent(subAgent=spec-editor, title=Apply spec edits)` with the exact changes.

**A failed dispatch ends the run.** If dispatch fails or `spec_<slug>.md` is missing on disk when the agent returns, report the agent's error and stop.

Offer no next step or retry, including `brainstorm-how`. Never present a failed write as a finished spec.

Check the file on disk even if the agent says "done".

### 4. Interview the user on every open question

Give the spec's open entries to [interview-for-decisions](../interview-for-decisions/SKILL.md) in document-question mode. Exclude every entry under `### Deferred design questions`.

For an external dependency, recommend keeping the linked question open. State the assumption that lets the spec proceed.

Before the interview, save the baseline copy and run the first checks in step 5. Send `spec-editor` the decisions, rationale, cited sources and gate failures in one call.

A separate call for the answers would make the editor read the whole spec twice.

### 5. Self-review the spec once, with fresh eyes

Use the self-review operation of [check-spec-and-plan](../check-spec-and-plan/SKILL.md) for the gates below. Follow the Review loops rules in [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md) in every round.

Copy the spec to the session scratchpad before the first gate run. The copy is the only baseline because `git diff` omits the untracked spec.

Run `/check-spec-and-plan validate --spec-only <spec>` before the step-4 interview. Include any failures in the interview's `spec-editor` call. Repeat the checks after every `spec-editor` call in this step.

Send all accepted findings and current gate failures to `spec-editor` in one call per round.

Allow at most 2 calls to fix gate failures. Count the interview call as the first. If any gates still fail after the second, report the failures and stop the step.

Section limits and the criterion cap qualify for the single reorganization pass below.

Treat exit 1 as a finding to fix. For exit 2 or a `FAIL exit=2` line, inspect the diagnostic.

If the spec has a formatting error such as an unclosed code fence, send it to the appropriate editor and rerun the checks.

If the command is invalid, a dependency is missing or a template is unavailable, report the check as failed. Do not mark the spec as validated.

**If the spec exceeds a section limit or has more than 64 user criteria, dispatch `spec-editor` exactly once to reorganize it within the template limits.**

Tell the editor to rank each list by usefulness before trimming it. Keep the most useful items regardless of when the author wrote them.

If a section or the criterion count still exceeds its limit, stop the step. Propose separate specs for changes the team can ship independently and explain their dependencies.

Recommend starting with the most valuable change those dependencies allow. Ask the user before splitting.

A second pass would cut content the user approved. Only the user can decide whether to split the work.

Then dispatch `agent(subAgent=spec-reviewer, effort=high, title=Fresh-eyes review of spec)` in the background. Supply only the spec path and assign the checks below.

- Always verify [source access and self-containment](../../formats/document-sources.md) from the spec alone. Flag missing context, broken anchors and unsupported claims.

- Always ask **"How would this break?"** Use the boundary and failure-category checklists to challenge omissions and unjustified `None` entries.

  Check Happy Path, Failure Scenarios and Corner Cases in template order. Require coverage or an explicit N/A reason for every listed failure and edge case.

- Always check that every Goal meets the SMART standard. It must be specific, measurable, achievable, relevant and time-bound. The limits gate skips this check.

- Always check EARS titles against [acceptance criteria](../../formats/tac.md). Each `#### UTAC-n:` title must use a fitting EARS pattern, name a concrete system and summarize the entire body.

- Read `qualitative_pass` from `<scratchpad>/sdd_<session_id>.json`. Only when true, check for placeholders, contradictions, ambiguity, completeness and ease of human review. Exclude PR-size, plan-contradiction and Scope.

Decide each finding yourself. Send every accepted finding and current gate failure to `spec-editor` in one call.

After that batch, rerun the gates and run `diff -u <copy> <spec>`.

Dispatch `agent(subAgent=spec-reviewer, effort=high, title=Fresh-eyes review of spec edits)` in the background with the diff and spec path.

The reviewer judges only the changed lines, with enough context to understand them.

Decide each finding yourself. Send every accepted finding and current gate failure to `spec-editor` in one final call. Report any remaining gate failures to the user.

Apply confirmed fixes now so the user need not judge those findings again or review a spec with known defects.

Report all findings from both reviews in one block. For each, say whether you applied or skipped it and why.

Name any checks the toggle disabled and disclose that no reviewer read the final batch of edits.

Review the full spec once. Then review only the editor's changes, once. After the final batch, run the automated checks without another review.

Check missing details against the recorded replies. A fresh reviewer sees only what the spec explains.

Reviewing the changes can catch defects or failed checks introduced by the editor before the user reads the spec.

### 6. Offer `brainstorm-how`

Before handoff, pass the actual problem and follow-up brief paths to `spec-editor` for the [local interview record](../../formats/document-sources.md#local-interview-record). Skip this when no brief exists.

Verify each brief appears intact once. Compare the [public copy](../../scripts/extract-public-document.py) with the reviewed spec. Stop on any change to its content. Keep the local record out of publication.

Give the user the spec's path and offer `brainstorm-how`. Do not run it in this session.

## Flowchart (human-facing)

Skip the [flowchart](assets/flowchart.md) during a run. It helps human readers follow the steps above, which take precedence. Regenerate it whenever the flow changes.
