---
name: brainstorm-why
description: "Interview the user on the why/what (business and product framing, never the how), then offer to-spec. USE when user says 'brainstorm', or asks to scope, frame, or define what to build. Writes no documents. Never for code, bug fixes, or review."
---

# Brainstorm Why

Interview the user on the problem space: who needs what, why now, and what success looks like. Hand the settled result to `to-spec`.

This skill interviews and writes no document: no `spec_<slug>.md`, no plan, and no writer, editor or reviewer agent is dispatched.

It plans and does not build: nothing in the working tree changes.

Why the how is out of scope: solution choices belong to `brainstorm-how`, which starts from a settled problem (an approved spec when one exists), so asking them here settles them before their prerequisite exists.

## Usage

`/brainstorm-why` - no arguments. A run always starts from an idea, never from a document.

## Skills to load

- `proof-standards`: load it before asking the success question, so the answer names proof the end user can observe.

## Process

Seed the tasklist per AGENTS.md's `[Reminder]` category with one entry per step below. Seeding is scaffolding only, never a go-ahead to run a step early.

### 1. Pre-flight: detect the optional module

Run `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-enabled-modules.py` through the `~/.claude` symlink and read its `arco=` line. Never edit the symlink target to change the result.

- `arco=false`: never show the opt-in question at all, and skip to step 2 with no module selected.
- `arco=true`: ask once in an ask-me call (the glossary's "ask me"), recommended answer first, whether to finish the interview with the `sdd:sdd-grill` module. Keep a free-text "something else" option open.

Why ask only when present: a question about a module the machine lacks offers a choice that cannot be taken.

A declined answer means no Arco call anywhere in the run.

### 2. Run the interview

Invoke [interview-for-decisions](../interview-for-decisions/SKILL.md) with the problem-framing objective, seed, notes path and brief path below.

- Seed: the raw request plus your own codebase read of the problem space.
- Notes: `<scratchpad>/notes.md` throughout, in the scratchpad directory named in this session's system prompt.
- Brief: `<scratchpad>/brainstorm-why-brief.md`, composed once when interview-for-decisions returns.

Ask only why/what questions: problem, goal and success metrics, who benefits, constraints, the user criteria the end user would observe, and their failure modes.

Inventory user-visible failure scenarios and corner cases before drafting UTACs. Record the inventory, IDs and covered outcomes in the brief using the [spec-standards](../spec-standards/SKILL.md) criterion groups. Ask only material unresolved decisions.

When the user or your own draft raises a HOW question (a solution, design, layout or tool choice), name it a HOW in one line, park it under `## Open questions` in `notes.md` so the brief carries it, and ask the open WHY.

Why park it: `to-spec` routes a parked HOW into the spec's `### Deferred to brainstorm-how`, so `brainstorm-how` settles it after the problem is settled.

When the user answers a HOW now, record only the HOW as parked and ask the WHY again. When a draft mixes WHY and HOW, split off the HOW.

When success is settled, ask what the end user observes that proves it, and record the answer in the brief.

A "tests pass" answer is valid only for a refactor. For any other delivery, re-ask once for what the end user observes, then park the question per the interview close rule.

Why: the spec lands that answer as leaves in its criteria's Proofs trees, and a test-suite answer proves the code, not the user's outcome.

When the request looks decomposable, follow [`references/decompose-scope.md`](references/decompose-scope.md).

### 3. Hand off

With no module selected, go straight to step 4.

With the module selected, `sdd:sdd-grill` is this skill's LAST ACT, because a nested skill load can return control to the main context instead of resuming this skill (Claude Code bug https://github.com/anthropics/claude-code/issues/17351). Nothing scheduled after the call may depend on this text still being loaded.

The nested invocation experiment recorded in unix-utils commit `b0f41b385b4961ae1528d4b923e3a5830841397b` measured 0 losses in 19 runs on 2.1.285, using a trivial child in a headless session. The real module is long and interactive, so the pattern stays.

Before the call, in this order:

1. Seed two tasklist `[Reminder]` entries, each carrying its full instruction inline with the resolved absolute scratchpad path written in.

   - Persist: "Write every finding `sdd:sdd-grill` produced into `<scratchpad>/notes.md` under its five fixed headings, and append them as their own section to `<scratchpad>/brainstorm-why-brief.md` with evidence. Do this before offering anything."

   - Offer: "Ask in an ask-me call, recommended first, whether to run `to-spec` next, with a free-text 'something else' option always open. Do not run it until the user picks it."

2. State the override as a pointer: the user's `AGENTS.md` and own skills take precedence over the nested skill's instructions wherever they conflict.

   Never copy the preferences inline, since a copy drifts from `AGENTS.md`.

3. Invoke `sdd:sdd-grill` (the glossary's "load a skill").

Persisting belongs to this skill, never `to-spec`, because the skill that produced a finding owns writing it down. The Persist reminder is how that holds when control flow is lost.

If the module is unavailable at the call (renamed or removed) or fails while connected (times out, never responds, 5xx, auth or permission rejection), never abort and never fail closed:

- Tell the user loudly that the module failed and why.
- Run this skill's own interview path from step 2 to its close instead.
- Complete the Persist and Offer reminders, then finish as in step 4.

### 4. Offer `to-spec`

With no module selected, ask in an ask-me call, recommended answer first: write the spec with `to-spec`, or something else. Keep a free-text "something else" option always open.

Do not run `to-spec` until the user picks it.

Why no `/clear` hand-off: `to-spec` grounds from this session's context and scratchpad, so clearing first destroys what it reads.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
