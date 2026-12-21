---
# performance-check budget override, approved by the user 2026-07-27.
# This file governs both renderings a flowchart.md carries, and the two always
# load together on the same run - so splitting it would create the co-loading
# pair this skill's own rule forbids, and trimming to 1024 would delete the
# pseudo-code rules rather than tighten them.
words-budget: 2048
---

# Authoring a procedural skill's assets/flowchart.md

Read this before writing or regenerating one.

Start the file with `words-budget: off` and `lines-budget: off` in the front matter, per [budget overrides](budget-overrides.md).

Add an H1 title and a preamble for human readers. Explain that SKILL.md's numbered steps take precedence if the two disagree.

Follow the preamble with these sections.

1. `## Glossary`. Apply [doc-sections-standards](../../doc-sections-standards/SKILL.md). Define terms in context. Prioritize acronyms and flags, modes, or statuses that change decisions. Use `None.` when every term is familiar.

2. `## Flowchart`. Show the skill's control flow in Mermaid. Split at phase boundaries when the diagram would exceed the complexity checks.

3. `## Pseudo-code`. Render the same steps in pseudo-code. Each step references its diagram node id.

Write the diagram first so the pseudo-code can reference its node ids.

## The diagram stands alone

Readers should understand the entire skill from the diagram alone.

Spell out every step this skill owns. Never replace a range with a pointer like "mirror steps 1-8 as tasklist entries" or label a node with a bare section number.

For calls into another skill, follow [Calls to other skills](#calls-to-other-skills).

A pointer forces readers back into SKILL.md and goes stale when the step number changes.

## Every node carries an id

Prefix each label with its id and `. ` (`5. Persist all 3 answers to scratchpad/sdd_session.json`).

Number main-line nodes from top to bottom within each diagram (`1`, `2`, `3`, …). Include triggers and decisions.

Give each branch node the decision's number plus a letter (`5a`, `5b`, `5c`). Resume the main line at `6` where branches rejoin.

If one branch ends in an abort, stop or skip and another continues, only the terminal branch gets a letter. The continuing branch forms the main line.

Assign letters depth-first. Number every node on a branch (`5b`, `5c`) before assigning letters to its sibling.

Give loop body nodes letters based on the loop decision. The exit edge continues the main line.

A node where 3+ branches converge takes a plain main-line number, since no single decision owns it.

A fork inside a lettered branch appends a digit (`5c1`, `5c2`).

At deeper levels alternate letters and digits (`5c1a`, `5c1a1`), one character per level. Never use consecutive digits such as `5c11`, which obscures the nesting in `5c1a`.

Use the same lettering for branches that never rejoin, even when they start at a plain node.

Number a fixed set of siblings using its subgraph ID. For example, a tasklist seed at `2` holds `2a` through `2j`.

If a subgraph only groups a loop body or phase, give it no ID. Number its nodes like other main-line or branch nodes.

Lettering fifty loop-body nodes off one id would double-letter and collide with nested-fork digits.

After every regeneration, renumber any displaced nodes so the sequence has no gaps.

Prefix each Mermaid node ID with `n` in the edge list (`n5c1`) to match its numbered label.

When a node corresponds to a SKILL.md step, keep `Step N ·` after the ID (`9. Step 4 · Interview (Socratic rounds)`). The ID gives the diagram position.

Normalize a bare `N. ` marker into that form, so no label opens with two bare numbers (`3. Step 1 · Glob the CWD`, never `3. 1. Glob the CWD`).

Readers can use the ID to request a change like "drop 5c1" and see the order without tracing arrows.

Regeneration can renumber nodes without warning. Never cite a diagram ID in SKILL.md, another flowchart, a commit or a code comment.

## The pseudo-code rendering

Use a ```python fence and Python-like syntax for highlighting. The pseudo-code does not run.

Under `## Pseudo-code`, explain in one line that function names represent orchestrator actions. Otherwise readers may search the repo for an API like `implement_loop_state`.

Add a comment with the diagram node ID to each step, such as `# 19c ·` before the line or at its end.

Use the plain ID. Reserve the `n` prefix for Mermaid identifiers.

Matching IDs let readers compare both versions and use `grep` to find a node with no corresponding comment.

Explain this check in the preamble so future editors know why the comments matter.

Keep the diagram's `Step N ·`/`§N` markers so readers can match each step across SKILL.md, the diagram and the pseudo-code.

Use Python control flow, such as `while` for a retry loop, `match` for a script verdict and early `return` for a halt.

Prefer a named helper (`def halt():`) over duplicating a terminal branch at each of its call sites.

Put the node label in a comment. Never invent a parameter to hold it.

State invariants such as "ONLY this script sends a unit to the gates" in comments when no expression captures the constraint.

If a Python construct conflicts with a diagram edge, follow the diagram and explain the difference.

If a retry returns to dispatch and skips activation, use an inner `while True` and explain why in a comment.

Nested branches make the sequence harder to trace in a diagram. Pseudo-code makes it harder to see where branches converge.

Readers can check either view against the other. Neither uses model context because skills never load the asset.

## What the flowchart covers

- The trigger/invocation that starts the skill, its steps/phases, and every loop's exit condition.
- User-interaction points: questions asked (interviews, toggles) and manual gates where the human approves flow to continue.
- Durable-state writes: scratchpad/run-state updates, plus **one node per tasklist entry**, each with a short why.
- Delegation: skills loaded, and every subagent dispatch labeled with agent type, parallel (∥)/serial, and model/effort per the rule below.

- Hooks/scripts that steer the flow (state machines, Stop hooks).

## One node per tasklist entry

Word each node as the entry it creates: `Add to the tasklist a [Reminder] for Step 3: interview the user`.

For a fixed set, use a `subgraph` label to explain why the run creates entries before the first step. They survive compaction.

Use one node for a set whose size depends on the run. Say what it covers, such as one entry per plan task or review cluster.

A range hides individual steps, so a reader checking the timeline can miss a task the run never created.

## Scope it to this skill's own flow

Show the incoming and outgoing edges of a call. Leave its internal steps to the called workflow.

Keep a call's inputs and returned outcomes only where they explain what the caller does.

Only the called workflow tracks changes to its steps. A copy here can go stale without readers noticing.

Showing only the caller's steps also makes its flow easier to check.

Bad: a dispatch node listing the five skills an agent preloads, or a hook node spelling out its auto-approved write paths. Good: `Dispatch tdd-green-coder (agent-pinned, background, serial)`, `Hook: check-reviewer-writes`.

### Calls to other skills

Show each call as a `:::skill` node labeled with the callee's slash command, such as `Run /address-verdicts with the selected findings`.

Keep the callee's steps in its own `assets/flowchart.md`. When that file exists, link to it next to the caller's diagram.

## Model and effort come from the agent file

Use `agent-pinned` whenever `agents/<name>.md` pins `model:`/`effort:`. Never copy the values or `maxTurns`.

Specify a tier only when the caller chooses it, as with an unpinned agent like `general-purpose` or a per-call override.

Separate the parts with `·`. Always include ∥/serial and background/foreground because the caller decides both.

Changing a tier in the agent file would require finding and updating every diagram that copied it.

All four copied effort values here went stale. Two read "default effort" for agents now pinned `low`. Two more read "inherits".

## Node kinds and rendering

Mark node kinds with the shared classDef legend (`:::start` trigger, `:::gate` question/approval, `:::dispatch` subagent, `:::state` durable-state write, `:::skill` skill call or load, `:::hook` hook/script).

Copy the legend verbatim from an existing flowchart.md so every skill renders the same node kinds consistently.

Link the flowchart from SKILL.md with a one-line instruction telling the model never to load it.

Author the diagram under the `mermaid-diagrams` skill. Regenerate it whenever the workflow changes and validate the render with `mmdc`. On failure, dispatch `agent(subAgent=mermaid-fixer, title=Fix skill flowchart)`.

## Verify both renderings before you finish

Extract all declared Mermaid node IDs and all IDs in pseudo-code comments. Diff the two sets to verify coverage.

Coverage below 100% means a step is missing.

Use `check-doc-format.py` to check the file's prose density. Fenced blocks are skipped, so a violation in the preamble identifies prose to revise.

Adding pseudo-code roughly doubles the file size. The `off` front matter exempts the file from bundled-resource budgets.
