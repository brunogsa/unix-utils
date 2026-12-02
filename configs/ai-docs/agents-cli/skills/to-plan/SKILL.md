---
name: to-plan
description: "Turn already-held context into plan_[slug].md by dispatching plan-writer, then self-review it. USE when the user says 'write the plan' or 'to-plan', or brainstorm-how offers it. Interviews only to settle open questions; a spec is optional."
---

# To Plan

For `example <section>`, return the requested section from the [finished plan example](references/plan_2027-contract-merge.md). This lookup writes nothing and completes before the authoring workflow.

Write `plan_<slug>.md` from context that already exists, self-review it, and offer `sdd-to-linear`.

This skill consumes context and never builds it.

It builds no context through an interview - it asks only to settle the written plan's open questions - writes no findings of its own, and appends nothing to any brief or to `notes.md`.

Why: the skill that produced a finding owns persisting it, so a `to-plan` that had to append would be repairing an upstream skill's omission.

The document conventions - naming, template, self-review gates - live in the `spec-driven-development` library.

Read it by path (`~/.claude/skills/spec-driven-development/SKILL.md`); it is a library with no procedure to run, so a skill load (the glossary's "load a skill") adds nothing over reading the file.

## Skills to load

- `evidence-standards`, for the proof catalog and its cross-cutting rules, at step 3.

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

One ask-me call (the glossary's "ask me"), recommended answer first, before anything is dispatched:

- **"Every line traces to an AC?"** - `traces_to_ac`.
- **"Right-sized plan?"** - `right_sized`.
- **"Qualitative pass?"** - `qualitative_pass`, default yes.

Persist the answers to `<scratchpad>/sdd_<session_id>.json` as booleans under exactly those three field names, keeping any other field already in the file.

Answer them fresh each run, and never write them into the plan or any committed file.

A no on `qualitative_pass` drops the qualitative checklist and nothing else; the fail-closed judged checks run regardless.

Why ask here: the toggles gate the document, not the interview, so the interview skills never need to know about self-review mode.

### 3. Settle the agreed proof list

Use `evidence-standards` to select the proof rows to cite.

Reuse the final-user verification, the proof list and the prod-check intent from the spec's `## How success is verified (final user's view)` or from `<scratchpad>/brainstorm-how-brief.md`, and ask only for what neither records, once.

With no recorded proof list, propose items yourself, each citing the closest catalog row by its delivery-type name, and ask the user to confirm them in one ask-me call, recommended answer first. Ask the final-user verification and `Prod check after deploy: yes|no` in that same call, on every tier.

Pass the confirmed result to `plan-writer` in step 4, to record in the plan's `## Verification`.

Why once: a question already answered upstream makes the user repeat a decision they already gave.

### 4. Dispatch `plan-writer`

Derive a short kebab-case `<slug>` from the spec when one exists, else from the original request in the briefs or session context, without asking the user.

`plan-writer` loads `task-breakdown` over the work, under the [spec-driven-development](../spec-driven-development/SKILL.md) authoring contract; this session does not load it.

Dispatch `agent(subAgent=plan-writer, title=Write the plan)` in the background and wait for it. Pass it:

- The absolute path to `notes.md` and to each existing brief, since a dispatched subagent gets its own different scratchpad directory.
- The slug.
- The spec's path, when one exists.
- An instruction to wrap the body of every machine-facing section the human will not read in a `<details>` block collapsed by default, with the `##` heading left outside the block.

Machine-facing means the derived `## Files to Create or Modify` union and any other section written for scripts or the executing agent.

Why the heading stays outside: a script grepping `## ` and a reader's outline both still find every section.

**This session never writes the plan itself.** Every later edit goes through `agent(subAgent=plan-editor, title=Apply plan edits)` carrying the exact changes.

**A failed dispatch ends the run.** When the dispatch errors, or returns and `plan_<slug>.md` does not exist on disk, report the failure with the agent's error and stop.

Offer nothing, not `sdd-to-linear` and not a retry, and never present the failed write as a finished plan.

Check the file on disk, never the agent's "done" message alone.

Then check the written plan: every machine-facing section body sits inside a collapsed `<details>` block with its `##` heading outside it, fixing each miss through `plan-editor`.

### 4. Interview the user on every open question

Read the plan's `## Open Questions` section. When it is empty, skip this step.

Interview the user on every entry before any review runs, with an ask-me call: recommended answer first, each question self-contained - why it exists, what changes per option, and the thing decided quoted rather than named by id or line.

Cluster every question open at the same moment into one call, at most 4 per call, and use more calls when there are more.

Settle each question in the interview by default. Apply each answer through `agent(subAgent=plan-editor, title=Apply plan edits)`: remove the answered entry from `## Open Questions` and write the decision where it belongs in the plan.
Pass that dispatch the reasoning and every source the question cited, for the decision's `__because__` and the `[Why]` of any rule it sets.

Why: the question's text is gone once the ask-me call returns, and `plan-editor` sees only what it is handed, so research left in the question is lost.

Keep an entry in `## Open Questions` only when the user explicitly says to keep it open, typically because they don't know either and it needs discovery. Never keep one on your own judgment.

For a question only an external party can answer (another team, a vendor), the interview's recommended option is a `[Clarify]` task over keeping it open, plus a stated premise the plan proceeds on until the answer lands. Its tracker issue blocks only the tasks the premise cannot cover, typically the deploy.

Why a clarify task: an `## Open Questions` entry blocks nothing in the tracker, so dependent work can start before the answer lands.

Why a premise: waiting on another team stalls the plan, while a premise that names what a contrary answer reopens costs one targeted edit if it proves false. Asking the party runs in parallel and never freezes the plan.

Carry the task's full shape inline in the `plan-editor` dispatch - heading, body fields, Task Details entry, and each dependent's `- Task N` bullet - because `plan-editor` reads only the plan and its instructions. Request the clarify-task shape from [spec-driven-development](../spec-driven-development/SKILL.md).

Why before the review: the reviewer judges the settled plan, so reviewing a plan with open questions reviews text the answers will change, and the review would run twice.

Why settle by default: the common path is a plan with no open question left, and an entry the user never chose to keep is a decision this session skipped asking about.

### 5. Self-review the plan once, with fresh eyes

Use the self-review operation of [spec-driven-development](../spec-driven-development/SKILL.md) for the gates below.

Before the first gate run, copy the plan file to the session scratchpad. The plan is untracked in git, so `git diff` shows nothing, and the copy is the only baseline.

Run the deterministic gates first with `/spec-driven-development validate <plan> [<spec>]`, passing the spec path when one exists, and fix each miss through `plan-editor`. Re-run the same gates after every `plan-editor` batch in this step, and send each new miss back through `plan-editor` the same way.

A runner exit of 1 is a finding to fix. **Exit 2, or a `FAIL exit=2` line, means a gate could not run** - report it to the user, never route it to `plan-editor`, and never count the plan as gated.

Then dispatch `agent(subAgent=plan-reviewer, effort=high, title=Fresh-eyes review of plan)` in the background, pointed at the plan file alone (plus the spec path when one exists).

Its qualitative leg runs only when `qualitative_pass` is true, read back from `<scratchpad>/sdd_<session_id>.json`; its fail-closed judged checks run regardless.

Decide each finding yourself and dispatch `plan-editor` with the ones you accept.

After the last `plan-editor` batch and its gate re-run, run `diff -u <copy> <plan>` and dispatch `agent(subAgent=plan-reviewer, effort=high, title=Fresh-eyes review of plan edits)` in the background, pointed at that diff and the plan path. It judges only the changed lines, plus enough context to read them.

Decide each of that review's findings yourself, the same way, and dispatch one last `plan-editor` batch with the ones you accept. No review follows that batch, so there is no loop.

Why apply them now: a confirmed defect left for a later step reaches the human unfixed, and asking the user what to do with the findings hands back a judgment this session already holds.

Report every finding to the user in one block, applied or skipped with the reason, naming any check skipped by toggle. Include the post-apply review's findings in that same block, each applied or skipped with the reason, and say that no review read the last batch's edits.

The full review runs once per plan, never twice over the same text. The post-apply review reads only the editor's diff and runs once. The batch that applies its findings gets the gates, never another review.

Why fresh eyes: this session never wrote the plan, but it holds the context and would read the plan as complete from memory.

Why the post-apply review: a `plan-editor` applying findings can break a gate or add a defect, and nothing downstream reads the plan again before the human does.

### 6. Offer `sdd-to-linear`

Give the user the plan's path and offer `sdd-to-linear`, with a free-text "something else" option always open. Do not run it in this session.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
