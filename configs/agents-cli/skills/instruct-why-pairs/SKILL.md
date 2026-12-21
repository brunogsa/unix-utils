---
name: instruct-why-pairs
description: "Rules for writing [Instruction]/[Why]/[Example] marker pairs. Load before editing the global AGENTS.md or any *-standards skill. Never for a repo's own AGENTS.md or CLAUDE.md."
user-invocable: false
---

# Instruction and why pairs

## Counting conventions

Each bullet has one marker so `grep` can count it without an LLM. Headings, introductory prose and factual notes have no markers.

- **`[Instruction]`** states one constraint that makes sense without its heading. If you can obey one part while breaking another, you have two constraints.

- **`[Why]`** gives one rationale per instruction and adds no constraint. Include only reasons that affect decisions. Combine them in one nested bullet that reads naturally after "because."

- **`[Example]`** illustrates a rule or rationale with a snippet, table, comparison or list clarifying a term. Exclude abstract restatements, aphorisms, pointers and directives relabeled to escape the count.

- **`CRITICAL`** is an optional prefix for instructions that break ties. Use it sparingly. The script caps the percentage of instructions that carry it.

The global AGENTS.md, `*-standards` skills and this file use markers. A repo's own AGENTS.md or CLAUDE.md never uses them, including in unix-utils and its companion repos.

Place each instruction at the left margin. Indent its [Why] and [Example] markers beneath it. Keep code fences at the margin and never nest instructions.

## Audience and scope

- [Instruction] Put each rule in the narrowest scope that reaches everyone who needs it.
  - [Why] Global rules use context in every session. Skills and repository files use it only when loaded.

  - [Example] Put rules you always need in the global AGENTS.md, procedures you load on demand in a skill, and repository pitfalls, conventions and architecture in that repository's CLAUDE.md or agents.md.

## Splitting a fused constraint

- [Instruction] Write one constraint per instruction. Merge near duplicates and split only independent constraints.
  - [Why] A bundled directive hides a constraint from both the reader and the marker count.

- [Instruction] Address the root cause by stating the desired outcome across all affected cases.
  - [Why] A rule specific to one incident misses other cases with the same cause.

- [Instruction] When a marker exceeds the density cap, split its distinct constraints into separate sibling instructions.
  - [Why] Only why and example markers nest, so extra constraints need sibling instructions.

- [Instruction] When a why exceeds its limit, split the instruction and give each part a shorter why.
  - [Why] Each instruction allows only one why, so a shorter rationale needs a narrower constraint.

- [Instruction] Never compress distinct constraints to lower the count. Accept the increase after splitting and recover space only by merging duplicates or cutting rules.
  - [Why] Combining distinct constraints improves the count at the expense of readability.

- [Instruction] Cut instructions that Claude Code's system prompt, a tool description or a hook already enforces.
  - [Why] A redundant rule spends an instruction slot and reduces adherence without changing behavior.

## Nesting and flatness

- [Instruction] Never nest one instruction under another.
  - [Why] A nested rule hides inside a parent the reader skims as a single rule.

- [Instruction] If a parent states an independently violable constraint, keep its tag and make its child instructions top-level siblings.
  - [Why] The parent is itself a constraint, so flattening keeps each sub-constraint visible and separately counted.

- [Instruction] When a parent names only a topic, turn it into an untagged heading above its instructions.
  - [Why] A heading groups related rules without adding a false constraint to the count.

- [Instruction] Keep related instructions together in sequence.
  - [Why] Once instructions are flat, their order shows which rules belong together.

## Where rationale lives

In [Anthropic's training experiment](https://alignment.anthropic.com/2026/teaching-claude-why/), demonstrations alone yielded 15% agentic misalignment. The best reasoning examples yielded about 3%.

The study measured training outcomes. It did not test instruction files.

- [Instruction] Use a why marker for text that reads after "because". Never append it after `--`. Keep restatements of the action in the instruction.
  - [Why] Inline rationale is untagged, so the count silently misses it.

- [Instruction] Check untagged prose under a marker. Give each hidden instruction its own instruction/why pair and fold any extra rationale into the existing why.
  - [Why] An unmarked directive escapes the count. An unmarked second rationale hides a stacked why.

- [Instruction] Give every instruction exactly one why. Combine multiple reasons in that bullet.
  - [Why] One rationale per instruction keeps its reasons together and countable.

- [Instruction] Explain what changes the reader's decision in each why. If you cannot identify the stakes, investigate or ask.
  - [Why] Readers need the stakes to apply a rule. An unstated stake can signal an unnecessary rule.

- [Instruction] Name the cost the rule avoids, not the mechanism behind it.
  - [Why] Repeating how a rule works leaves readers unable to judge when to apply it.

## Placing whys, examples, and code fences

- [Instruction] Indent the single why and any examples one level under their instruction, with the why first.
  - [Why] Nesting binds each entry to the instruction it explains.

- [Instruction] Start each code-fence example at the left margin.
  - [Why] A left-aligned fence stays readable and parseable. Order binds it to the preceding instruction.

- [Instruction] Pair a concrete bad example with its corrected version.
  - [Why] A restatement shows no real case. A bad example alone leaves the reader guessing at the fix.

## Headings and the groups they cover

- [Instruction] In the global AGENTS.md and `*-standards` skills, name the topic in each heading. Reserve rules for the instructions below it.
  - [Why] A heading repeating its instruction adds reading time and can drift.

- [Instruction] Never give a heading exactly one instruction. Group related rules under a shared topic or under subheadings of a common parent.
  - [Why] Grouping related rules keeps the outline near 16 headings instead of 80 repeated rule titles.

IFScale and emphasis-salience research link higher instruction counts and CRITICAL ratios to lower adherence in modern LLMs.
