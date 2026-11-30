---
name: brainstorm-how
description: "Interview the user on the how (architecture, approach, alternatives, risks) for a settled problem, before a plan. USE on 'brainstorm how', 'brainstorm the HOW', 'how should we fix/build this'. Then offer to-plan. Not for why/what, code, review."
---

# Brainstorm How

Interview the user on the solution space: architecture, approach, and risk. Hand the settled result to `to-plan`.

This skill interviews and writes no document: no `plan_<slug>.md`, and no writer, editor or reviewer agent is dispatched.

It plans and does not build: nothing in the working tree changes.

Why the why/what is out of scope: problem framing belongs to `brainstorm-why`, and this skill starts from a problem that is already settled, so re-asking it reopens what is already settled.

Why a spec is optional: a small change can have its why/what settled by an investigation doc, a ticket or a thread, and forcing the full `brainstorm-why` then `to-spec` pipeline on it is overkill.

A spec is useful when it exists, but never a precondition.

## Skills to load

- `evidence-standards`, for the proof catalog and its cross-cutting rules, at step 2.

## Usage

`/brainstorm-how` - no arguments. A run starts from a settled problem, never from a raw request.

An approved `spec_<slug>.md` in CWD is the best seed but is optional.

Resolve it before step 1:

- **Exactly one `spec_*.md`** → use it, printing the resolved path.
- **Several** → list them numbered and ask which one in an ask-me call (the glossary's "ask me").
- **None** → proceed without one, seeding from the settled problem as found in the conversation and any artifacts the user points at (investigation docs, tickets, threads).
  - If the why/what is genuinely still open, say so and suggest `brainstorm-why` instead of interviewing on it.

## Process

Seed the tasklist per AGENTS.md's `[Reminder]` category with one entry per step below. Seeding is scaffolding only, never a go-ahead to run a step early.

### 1. Run the interview

This skill wraps no module: it offers no choice at pre-flight, runs no `get-enabled-modules.py`, and nests no `Skill()` call.

It never offers `sdd-grill-tech`, even on a machine where the Acme plugin is present.

Why: `sdd-grill-tech` hard-requires an Acme-pipeline `domains/**/<initiative>/prd.md` with `status != draft`, which this design never produces, so a `spec_<slug>.md` in CWD can never satisfy it.

Read [`../brainstorm-why/references/interview-engine.md`](../brainstorm-why/references/interview-engine.md) and run it, never restating its discipline here. The engine lives under `brainstorm-why/` so that one directory owns it.

- Seed: the approved spec when one exists, otherwise the settled-problem sources (conversation and user-pointed investigation docs, tickets, threads), plus your own codebase read of where the change lands.
- Agenda: every `**HOW:**` entry under the spec's `### Deferred to brainstorm-how` subsection, each one a how-question earlier stages left for this interview to settle.
- Notes: `<scratchpad>/notes.md` throughout, in the scratchpad directory named in this session's system prompt.
- Brief: `<scratchpad>/brainstorm-how-brief.md`, composed once when the engine's close criterion is met.

Ask only how questions: architecture, approach and alternatives, risks and their mitigations, and failure modes. Ground every question in the user's own conventions, read from their `AGENTS.md`, skills and code, and never import outside ones.

Why the brief matters: `to-plan` hands it to `plan-writer`, so it is a real downstream input and never a byproduct.

### 2. Settle the agreed proof list

Load `evidence-standards` first; its `references/catalog.md` holds the rows to cite.

Take each of these from the spec's `## How success is verified (final user's view)` when it records it, and ask only for the ones it lacks, once:

- **The final-user verification:** what the end user observes that proves the delivery succeeded.

- **The proof list:** with none in the spec, propose items citing the closest catalog rows by name, and ask the user to confirm them.

- **The prod-check intent:** `Prod check after deploy: yes|no`, asked on every tier.

Ask these in one ask-me call, recommended answer first.

Add the confirmed list and the prod-check intent to `<scratchpad>/brainstorm-how-brief.md`, so `to-plan` carries them into the plan's `## Verification`.

Why once: a question the spec already answers, or one asked again by `to-plan`, makes the user repeat a decision they already gave.

Why the brief: this skill writes no plan, so the brief is the hand-off that `plan-writer` reads.

### 3. Offer `to-plan`

Ask in an ask-me call, recommended answer first: write the plan with `to-plan`, or something else. Keep a free-text "something else" option always open.

Do not run `to-plan` until the user picks it.

Why no `/clear` hand-off: `to-plan` grounds from this session's context, `notes.md` and the brief, so clearing first destroys what it reads.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
