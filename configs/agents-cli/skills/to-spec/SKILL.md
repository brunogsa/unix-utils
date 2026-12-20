---
name: to-spec
description: "Turn an already-held interview into spec_[slug].md by dispatching spec-writer, then self-review it. USE when the user says 'write the spec' or 'to-spec', or brainstorm-why offers it. Interviews only to settle open questions; never for plans or code."
---

# To Spec

For `example <section>`, return the requested section from the [finished spec example](references/spec_proj-791-2027-contract-merge.md). This lookup writes nothing and completes before the authoring workflow.

Write `spec_<slug>.md` from context that already exists, self-review it, and offer `brainstorm-how`.

This skill consumes context and never builds it.

It builds no context through an interview - it asks about missing end-user proof before drafting and settles remaining open questions in the written spec - writes no findings of its own, and appends nothing to any brief or to `notes.md`.

Why: the skill that produced a finding owns persisting it, so a `to-spec` that had to append would be repairing an upstream skill's omission.

Use [spec-standards](../spec-standards/SKILL.md) for the document template and writing rules. Use [check-spec-and-plan](../check-spec-and-plan/SKILL.md) to review the written document.

## Usage

`/to-spec` - no arguments. It is model-invoked too, so a session that just finished `brainstorm-why` can reach it without the user typing the command.

## Skills to load

- `proof-standards`: load it before asking the success question, so the answer names proof the end user can observe.

## Process

### 1. Ground from what already exists

Read, and nothing else:

- The live session context.
- `<scratchpad>/notes.md`, in the harness scratchpad directory named in this session's own system prompt.
- `<scratchpad>/brainstorm-why-brief.md`, which carries the verbatim original request, every finding with its `file:line` evidence, and every decision with the alternatives it discarded.

Why these three only: they are where `brainstorm-why` persisted its findings, including any `sdd:sdd-grill` output, so nothing else needs re-deriving.

**No brief at that path means stop.** Tell the user `brainstorm-why` has not run, and offer it. Never reconstruct the brief from the conversation, since that is building context.

**An absent or empty `sdd-grill` section is not a gap.** Dispatch anyway, never ask the user to supply it.

Why: `sdd-grill` is opt-in at `brainstorm-why`, so a scratchpad without its output is a normal run.

If the brief and invocation omit what the end user observes to prove success, include that question in step 2’s pre-dispatch call.

A "tests pass" answer is valid only for a refactor. For any other delivery, re-ask once, then pass the question to `spec-writer` as an open question.

Pass the answer to `spec-writer` to land as leaves in the Proofs trees of the criteria it covers, since the spec has no separate verification section.

Parked HOW items in the brief need no step here: `spec-writer` routes each to `### Deferred to brainstorm-how` as a `**HOW:**` entry.

### 2. Settle the rigor toggle

Use one ask-me call before dispatch for the unresolved rigor choice and any outstanding final-user verification question, recommended answers first:

- **"Qualitative pass?"** - `qualitative_pass`, default yes.

Persist the answer to `<scratchpad>/sdd_<session_id>.json` as a boolean under exactly that field name, keeping any other field already in the file.

Answer it fresh each run, and never write them into the spec or any committed file.

A no on `qualitative_pass` drops the qualitative checklist and nothing else; the fail-closed judged checks run regardless.

Why ask here: the toggles gate the document, not the interview, so the interview skills never need to know about self-review mode.

### 3. Dispatch `spec-writer`

Derive a short kebab-case `<slug>` from the brief's original request yourself, without asking the user.

Dispatch `agent(subAgent=spec-writer, title=Write the spec)` in the background and wait for it. Pass it:

- The absolute path to `brainstorm-why-brief.md` in this session's scratchpad, since a dispatched subagent gets its own different scratchpad directory.
- The slug.
- The absolute path to this session's `notes.md`, when one exists, since the subagent cannot find it in its own scratchpad directory.

**This session never writes the spec itself.** Every later edit goes through `agent(subAgent=spec-editor, title=Apply spec edits)` carrying the exact changes.

**A failed dispatch ends the run.** When the dispatch errors, or returns and `spec_<slug>.md` does not exist on disk, report the failure with the agent's error and stop.

Offer nothing, not `brainstorm-how` and not a retry, and never present the failed write as a finished spec.

Check the file on disk, never the agent's "done" message alone.

### 4. Interview the user on every open question

Give the spec’s open entries to [interview-for-decisions](../interview-for-decisions/SKILL.md) in document-question mode. Exclude every entry under `### Deferred to brainstorm-how` because those design choices belong to the next interview.

For an external dependency, recommend keeping the linked question open with the premise the spec proceeds on.

Before this interview, make the first gate run of step 5, baseline copy included. Then send the returned decisions, rationale and cited sources to `spec-editor` in one call together with those gate misses.

Why one call: a separate editor run for the answers re-reads the whole spec for work the gate-fix call could carry.

### 5. Self-review the spec once, with fresh eyes

Use the self-review operation of [check-spec-and-plan](../check-spec-and-plan/SKILL.md) for the gates below. Every round here follows the Review loops rules in [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).

Before the first gate run, copy the spec file to the session scratchpad. The spec is untracked in git, so `git diff` shows nothing, and the copy is the only baseline.

Run the deterministic gates with `/check-spec-and-plan validate --spec-only <spec>`. The first run happens before the step-4 interview, and its misses ride in the interview's `spec-editor` call. Re-run the same gates after every `spec-editor` call in this step.

Every `spec-editor` call carries all the work of its round in one dispatch: the accepted findings plus every current gate miss, never one call per finding or per miss.

Run at most 2 gate-fix calls, counting the interview call as the first. When gates still miss after the second, report the remaining misses to the user and stop the step. A section-limit or criterion-cap miss is the exception and gets the single reorganize pass below.

A runner exit of 1 is a finding to fix. For exit 2 or a `FAIL exit=2` line, inspect the diagnostic. Route a malformed spec, including an unclosed fence, to the appropriate editor and revalidate. Report usage, missing dependencies or unavailable templates as gate failures and keep the spec ungated.

**A spec over its section limits, or holding more than 64 user criteria, gets one reorganize pass.** Dispatch `spec-editor` exactly once to reorganize it within the limits the template carries.

Tell it to rank each list most useful first before cutting it to its cap, so the cut drops the least useful items, never the last written.

When the re-run gates still fail on a limit or the criterion cap, stop the step. Propose independently shippable specs and explain their dependencies. Recommend shipping the highest-value scope first while respecting those dependencies, and ask the user before splitting.

Why one pass, then ask: a second reorganize only trims content the user agreed on, and only the user can decide that the work should become two specs.

Then dispatch `agent(subAgent=spec-reviewer, effort=high, title=Fresh-eyes review of spec)` in the background, pointed at the spec file alone, with four jobs:

- **Always - "How would this break?"**: challenge omissions and unjustified `None` against the boundary and failure-category checklists.

  Check Happy Path, Failure Scenarios and Corner Cases in template order. Require coverage or an explicit N/A reason for every listed failure and edge case.

- **Always - SMART Goals**: every Goal worded specific, measurable, achievable, relevant and time-bound, which the limits gate leaves unchecked.

- **Always - EARS titles**: every `#### UTAC-n:` title an EARS sentence per [EARS titles](../spec-standards/SKILL.md): fitting pattern, concrete system, whole-body summary.

- **Only when `qualitative_pass` is true**, read back from `<scratchpad>/sdd_<session_id>.json`: placeholders, contradictions, ambiguity, completeness, human-reviewable. Exclude PR-size, plan-contradiction and Scope.

Decide each finding yourself and dispatch `spec-editor` once with every finding you accept plus the current gate misses.

After the last `spec-editor` batch and its gate re-run, run `diff -u <copy> <spec>` and dispatch `agent(subAgent=spec-reviewer, effort=high, title=Fresh-eyes review of spec edits)` in the background, pointed at that diff and the spec path. It judges only the changed lines, plus enough context to read them.

Decide each of that review's findings yourself, the same way, and dispatch one last `spec-editor` call with every one you accept plus the current gate misses. Report any gate miss left after it to the user. No review follows that batch, so there is no loop.

Why apply them now: a confirmed defect left for a later step reaches the human unfixed, and asking the user what to do with the findings hands back a judgment this session already holds.

Report every finding to the user in one block, applied or skipped with the reason, naming any check skipped by toggle. Include the post-apply review's findings in that same block, each applied or skipped with the reason, and say that no review read the last batch's edits.

The full review runs once per spec, never twice over the same text. The post-apply review reads only the editor's diff and runs once. The batch that applies its findings gets the gates, never another review.

Why fresh eyes: this session never wrote the spec, but it holds the interview and would read the spec as complete from memory.

Why the post-apply review: a `spec-editor` applying findings can break a gate or add a defect, and nothing downstream reads the spec again before the human does.

### 6. Offer `brainstorm-how`

Give the user the spec's path and offer `brainstorm-how`. Do not run it in this session.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
