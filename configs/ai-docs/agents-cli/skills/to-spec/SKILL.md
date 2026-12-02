---
name: to-spec
description: "Turn an already-held interview into spec_[slug].md by dispatching spec-writer, then self-review it. USE when the user says 'write the spec' or 'to-spec', or brainstorm-why offers it. Interviews only to settle open questions; never for plans or code."
---

# To Spec

For `example <section>`, return the requested section from the [finished spec example](references/spec_proj-791-2027-contract-merge.md). This lookup writes nothing and completes before the authoring workflow.

Write `spec_<slug>.md` from context that already exists, self-review it, and offer `brainstorm-how`.

This skill consumes context and never builds it.

It builds no context through an interview - it asks only to settle the written spec's open questions - writes no findings of its own, and appends nothing to any brief or to `notes.md`.

Why: the skill that produced a finding owns persisting it, so a `to-spec` that had to append would be repairing an upstream skill's omission.

The document conventions - naming, template, self-review gates - live in the `spec-driven-development` library.

Read it by path (`~/.claude/skills/spec-driven-development/SKILL.md`); it is a library with no procedure to run, so a skill load (the glossary's "load a skill") adds nothing over reading the file.

## Usage

`/to-spec` - no arguments. It is model-invoked too, so a session that just finished `brainstorm-why` can reach it without the user typing the command.

## Skills to load

- `evidence-standards`: load it before asking the success question, so the answer names proof the end user can observe.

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

**A brief that lacks what the end user observes to prove success** gets one ask-me call before the dispatch, recommended answer first. Skip the call when the brief already carries it.

A "tests pass" answer is valid only for a refactor. For any other delivery, re-ask once, then pass the question to `spec-writer` as an open question.

Pass the answer to `spec-writer` as the content of the spec's "How success is verified (final user's view)" section.

Parked HOW items in the brief need no step here: `spec-writer` routes each to `### Deferred to brainstorm-how` as a `**HOW:**` entry.

### 2. Settle the rigor toggle

One ask-me call (the glossary's "ask me"), recommended answer first, before anything is dispatched:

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

Read the spec's `## Open Questions` section. When it is empty, skip this step.

Never interview, answer, or offer to answer an entry under its `### Deferred to brainstorm-how` subsection - leave every such entry as written.

Why: those are how-questions `brainstorm-how` owns, and settling one here decides the design before its owning stage runs.

Interview the user on every entry before any review runs, with an ask-me call: recommended answer first, each question self-contained - why it exists, what changes per option, and the thing decided quoted rather than named by id or line.

Cluster every question open at the same moment into one call, at most 4 per call, and use more calls when there are more.

Settle each question in the interview by default. Apply each answer through `agent(subAgent=spec-editor, title=Apply spec edits)`: remove the answered entry from `## Open Questions` and write the decision where it belongs in the spec.
Pass that dispatch the reasoning and every source the question cited, for the decision's `__because__` and the `[Why]` of any rule it sets.

Why: the question's text is gone once the ask-me call returns, and `spec-editor` sees only what it is handed, so research left in the question is lost.

Keep an entry in `## Open Questions` only when the user explicitly says to keep it open, typically because they don't know either and it needs discovery. Never keep one on your own judgment.

For a question only an external party can answer (another team, a vendor), the recommended option is to keep the entry open with the link to where it was asked, and state the premise the spec proceeds on meanwhile and what a contrary answer reopens.

Why: the spec keeps moving while the answer is chased, and the reversal note turns a "no" into one targeted edit.

Why before the review: the reviewer judges the settled spec, so reviewing a spec with open questions reviews text the answers will change, and the review would run twice.

Why settle by default: the common path is a spec with no open question left, and an entry the user never chose to keep is a decision this session skipped asking about.

### 5. Self-review the spec once, with fresh eyes

Use the self-review operation of [spec-driven-development](../spec-driven-development/SKILL.md) for the gates below.

Before the first gate run, copy the spec file to the session scratchpad. The spec is untracked in git, so `git diff` shows nothing, and the copy is the only baseline.

Run the deterministic gates first with `/spec-driven-development validate --spec-only <spec>`, and fix each miss through `spec-editor`. Re-run the same gates after every `spec-editor` batch in this step, and send each new miss back through `spec-editor` the same way.

A runner exit of 1 is a finding to fix. **Exit 2, or a `FAIL exit=2` line, means a gate could not run** - report it to the user, never route it to `spec-editor`, and never count the spec as gated.

Then dispatch `agent(subAgent=spec-reviewer, effort=high, title=Fresh-eyes review of spec)` in the background, pointed at the spec file alone, with two jobs:

- **Always - "How would this break?"**: every boundary and failure-category row instantiated or opted out, and every AC carrying a surfaced failure mode.
- **Only when `qualitative_pass` is true**, read back from `<scratchpad>/sdd_<session_id>.json`: placeholders, contradictions, ambiguity, completeness, human-reviewable. Exclude PR-size, plan-contradiction and Scope.

Decide each finding yourself and dispatch `spec-editor` with the ones you accept.

After the last `spec-editor` batch and its gate re-run, run `diff -u <copy> <spec>` and dispatch `agent(subAgent=spec-reviewer, effort=high, title=Fresh-eyes review of spec edits)` in the background, pointed at that diff and the spec path. It judges only the changed lines, plus enough context to read them.

Decide each of that review's findings yourself, the same way, and dispatch one last `spec-editor` batch with the ones you accept. No review follows that batch, so there is no loop.

Why apply them now: a confirmed defect left for a later step reaches the human unfixed, and asking the user what to do with the findings hands back a judgment this session already holds.

Report every finding to the user in one block, applied or skipped with the reason, naming any check skipped by toggle. Include the post-apply review's findings in that same block, each applied or skipped with the reason, and say that no review read the last batch's edits.

The full review runs once per spec, never twice over the same text. The post-apply review reads only the editor's diff and runs once. The batch that applies its findings gets the gates, never another review.

Why fresh eyes: this session never wrote the spec, but it holds the interview and would read the spec as complete from memory.

Why the post-apply review: a `spec-editor` applying findings can break a gate or add a defect, and nothing downstream reads the spec again before the human does.

### 6. Offer `brainstorm-how`

Give the user the spec's path and offer `brainstorm-how`. Do not run it in this session.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
