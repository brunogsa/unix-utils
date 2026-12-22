---
name: instruct-why-pairs
description: "Rules for writing [Instruction]/[Why]/[Example] marker pairs. Load before editing the global AGENTS.md or any *-standards skill. Never for a repo's own AGENTS.md or CLAUDE.md."
user-invocable: false
---

# Instruction and why pairs

## Counting conventions

Each bullet has one marker so `grep` can count it without an LLM. Headings, introductory prose and factual notes have no markers.

- **`[Instruction]`** states one constraint that makes sense without its heading. If you can obey one part while breaking another, you have two constraints.

- **`[Why]`** explains the instruction without adding a rule. Keep only reasons that affect decisions. Combine them in one nested bullet that reads naturally after "because".

- **`[Example]`** illustrates a rule or reason with a snippet, table, comparison or list that clarifies a term. Exclude restatements, sayings, pointers and rules disguised as examples to evade the count.

- **`CRITICAL`** is an optional prefix for instructions that break ties. Use it sparingly. The script limits the percentage of instructions with this prefix.

Use markers in the global AGENTS.md and in `*-standards/SKILL.md` only. Keep ordinary skills, supporting files and repository instructions in plain Markdown.

Place each instruction at the left margin. Indent its [Why] and [Example] markers beneath it. Keep code fences at the margin and never nest instructions.

## Audience and scope

- For each rule, choose the narrowest scope that reaches everyone who needs it.
  - Global rules use context in every session. Skills and repository files use it only when loaded.

  - Example. The global AGENTS.md holds rules every session needs. Skills hold on-demand procedures. Each repository's CLAUDE.md or agents.md covers its pitfalls, conventions and architecture.

## Splitting a fused constraint

- Give each instruction one rule. Merge near duplicates. Split rules only when readers can break one while following the other.
  - Combining independent rules makes it easy for readers and the marker count to miss one.

- Address the root cause by stating the desired outcome across all affected cases.
  - A rule specific to one incident misses other cases with the same cause.

- If a marked bullet exceeds the word or character limit, give each distinct rule its own top-level instruction.
  - Only reasons and examples can go under an instruction.

- When a reason exceeds its limit, split the instruction and give each part a shorter reason.
  - Each instruction allows only one reason. Narrower rules need less explanation.

- Never combine distinct rules to lower the count. Accept the increase after splitting. Save space only by merging duplicates or cutting rules.
  - Combining distinct rules makes each one harder to follow.

- Cut instructions that Claude Code's system prompt, a tool description or a hook already enforces.
  - Repeating a rule uses up the instruction budget and makes other rules easier to miss.

## Nesting and flatness

- Never nest one instruction under another.
  - Readers who skim a bullet for one rule can miss a second rule tucked inside it.

- If readers can break the parent rule while following every rule beneath it, keep its tag and move the nested instructions to the top level.
  - Readers can then see and count each rule separately, including the parent rule.

- When a parent names only a topic, turn it into an untagged heading above its instructions.
  - A heading groups related rules without adding a false constraint to the count.

- Keep related instructions together.
  - Once instructions are flat, their order shows which rules belong together.

## Where rationale lives

In [Anthropic's training experiment](https://alignment.anthropic.com/2026/teaching-claude-why/), the agentic misalignment rate was 15% with demonstrations alone and about 3% with the best reasoning examples.

The study measured training outcomes. It did not test instruction files.

- Use a why marker for text that reads naturally after "because". Never put the reason after `--`. Keep restatements of the action in the instruction.
  - The count misses reasons without a marker.

- Check unmarked text under each marker. Give each hidden rule its own instruction/why pair. Add any extra reasons to the existing why.
  - The count misses unmarked rules and reasons.

- Give every instruction exactly one why. Combine multiple reasons in that bullet.
  - One rationale per instruction keeps its reasons together and countable.

- Explain how each reason affects the reader's decision. If you cannot say what could go wrong, investigate or ask.
  - Readers need to know the consequences to apply a rule. A rule with no clear consequence may be unnecessary.

- Explain what ignoring the rule would cost. Skip explanations of how it works.
  - Repeating how a rule works leaves readers unable to judge when to apply it.

## Placing whys, examples, and code fences

- Indent the single why and any examples one level under their instruction, with the why first.
  - Indentation shows which instruction each entry explains.

- Start each code-fence example at the left margin.
  - Readers and parsers can recognize the fence and match it to the instruction above.

- Pair a concrete bad example with its corrected version.
  - A restatement shows no real case. A bad example alone leaves the reader guessing at the fix.

## Headings and the groups they cover

- In the global AGENTS.md and `*-standards` skills, name the topic in each heading. Reserve rules for the instructions below it.
  - Repeating a rule in a heading slows readers down and can leave an outdated copy.

- Never give a heading exactly one instruction. Group related rules under a shared topic or under subheadings of a common parent.
  - Grouping related rules keeps the outline near 16 headings instead of 80 repeated rule titles.

IFScale and research on emphasis link lower compliance in modern LLMs to longer instruction lists and a larger share of instructions marked CRITICAL.
