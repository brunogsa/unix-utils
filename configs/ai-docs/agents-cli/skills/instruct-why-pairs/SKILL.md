---
name: instruct-why-pairs
description: "Rules for writing [Instruction]/[Why]/[Example] marker pairs. Load before editing the global AGENTS.md, an AGENTS.md or CLAUDE.md in unix-utils or its companion repos, or any *-standards skill. Never for a work repo's instruction files."
user-invocable: false
---

# Instruction and why pairs

These rules govern every file that uses the `[Instruction]`/`[Why]`/`[Example]`/`CRITICAL` marker system. The global AGENTS.md (`~/unix-utils/configs/ai-docs/agents-cli/AGENTS.md`) defines the four markers.

The marker files are the global AGENTS.md, the AGENTS.md and CLAUDE.md files of unix-utils and its companion repos, and the `*-standards` skills. A work repo's instruction files never use markers. This file itself obeys the rules.

Each marker sits at the margin; its [Why]/[Example] indent beneath; code fences sit at the margin (can't indent cleanly); instructions never nest under instructions.

## Splitting a fused constraint

- [Instruction] Write one constraint per instruction - merge near-duplicate facets, split only the truly independent ones.
  - [Why] A bundled directive hides a constraint from both the reader and the marker count.

- [Instruction] Scope a rule to its root cause - the end state wanted, not the case that triggered it.
  - [Why] A rule written at one instance leaves its sibling cases uncovered.

- [Instruction] When a marker breaks the density cap, don't fix it like prose - an over-long marker is a signal of fused constraints, so split it into separate sibling instructions.
  - [Why] Only why and example markers nest, so extra constraints need sibling instructions.

- [Instruction] A too-long why is the same signal one level down - its instruction does too much, so split the instruction and each part gets its own shorter why.
  - [Why] A why can't split (one-why rule), so the only way to shrink it is to shrink what it justifies.

- [Instruction] Never re-densify a line to save instruction count - decomposing for density may raise the count, and that's the right trade; reclaim budget only by genuine merges or cuts.
  - [Why] Combining distinct constraints improves the count at the expense of readability.

- [Instruction] Cut any instruction the harness already enforces - one restated by Claude Code's system prompt, a tool description, or a hook is not load-bearing.
  - [Why] A redundant rule spends an instruction slot and reduces adherence without changing behavior.

## Nesting and flatness

- [Instruction] Keep instructions flat - never nest one instruction under another.
  - [Why] A nested rule hides inside a parent the reader skims as a single rule.

- [Instruction] A real parent - one stating a constraint you could violate on its own - keeps its tag, with its sub-constraints flattened to top-level siblings.
  - [Why] The parent is itself a constraint, so flattening keeps each sub-constraint visible and separately counted.

- [Instruction] A vacuous parent - one that only names a topic with no violable action - becomes an untagged header with its instructions nested beneath.
  - [Why] A header groups related rules without being miscounted as a constraint, since a header isn't an instruction.

- [Instruction] Cluster related instructions adjacently - a flattened group should still read as one topic in sequence.
  - [Why] Flattening trades nesting for order, so colocality is what keeps a scattered group legible.

## Where rationale lives

- [Instruction] Put every rationale in its own why marker; never inline it after `--` (reads after "because" → why marker; restates the action → instruction body).
  - [Why] Inline rationale is untagged, so the count silently misses it.

- [Instruction] Treat untagged prose under a marker as a smell - it usually hides a buried instruction or second why; promote to an instruction/why pair or fold into the why.
  - [Why] An unmarked directive escapes the count. An unmarked second rationale hides a stacked why.

- [Instruction] Give every instruction exactly one why - weave multiple reasons into that single bullet rather than stacking a second.
  - [Why] One rationale per instruction keeps its reasons together and countable.

- [Instruction] Make every why a real decision-shaping stake - if you can't name one, dig for it or ask, never ship filler.
  - [Why] Readers need the stakes to apply a rule. An unstated stake can signal an unnecessary rule.

- [Instruction] Name the cost the rule avoids, not the mechanism behind it.
  - [Why] Restating the mechanism reads as justified while giving no basis for the next case.

## Placing whys, examples, and code fences

- [Instruction] Nest each why and example one level under its instruction, why first, then any examples (one why; examples may repeat).
  - [Why] Nesting binds each entry to the instruction it explains.

- [Instruction] Put a code-fence example at the left margin, not indented under its instruction.
  - [Why] A left-aligned fence stays readable and parseable. Order binds it to the preceding instruction.

- [Instruction] Make each example a concrete shape, pairing a bad case with its good counterpart.
  - [Why] An abstract restatement fits no situation; a bad case alone leaves the fix to guesswork.

## Headings and the groups they cover

- [Instruction] In the global AGENTS.md and the `*-standards` skills, a heading names its topic, never a rule - the instructions below are the rules, so the heading must not restate one.
  - [Why] A heading repeating its instruction adds reading time and can drift.

- [Instruction] Never give a heading exactly one instruction - cluster related lone rules under a shared topic, or nest them under a parent heading's sub-headings.
  - [Why] Grouping related rules keeps the outline near 16 headings instead of 80 repeated rule titles.

Keeping the count low is the point: instruction count and CRITICAL ratio both track adherence decay in modern LLMs (IFScale + emphasis-salience research).
