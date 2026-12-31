# Research - instruction-count and CRITICAL-emphasis budgets

[The audit](../SKILL.md#budgets) applies local limits to Instruction Load, each component and each standard. A file can mark up to 16% of its rules CRITICAL.

See [`research-claudemd-budgets.md`](research-claudemd-budgets.md) for the separate CLAUDE.md line and word limits.

[`research.md`](research.md) links to all three files and summarizes the limits in a table.

## Instruction-count budgets

Instruction Load counts rules and entries in source files. A client can omit a listing, load a skill later or run an agent in a separate context.

The total cannot predict token use, skill activation or compliance.

The project uses temporary caps for components and standards above target. The user raised the global cap to 64. Restore the original limits once the counts fit their targets.

| Count | Temporary cap | Original target |
|---|---:|---:|
| Global marked instructions | 64 | 32 |
| Common marked instructions | 200 | 128 |
| Canonical roles | 31 | 16 |
| Discoverable skills | 90 | 64 |
| Instruction Load | 512 | 256 |

The four temporary component caps add up to 385. The original targets total 240. Each component must pass independently.

For example, 32 roles fail even when the total stays below 512.

The audit checks declared common budgets separately against the same common limit. Only measured rules enter Instruction Load.

The [classification table](../SKILL.md#counting-rules-and-entries) lists which standards count toward the common total. Each standard's own cap is its `instructions-budget` frontmatter.

### What IFScale measured

Jaroslawicz et al., *How Many Instructions Can LLMs Follow at Once?* https://arxiv.org/abs/2507.11538

IFScale tested keyword inclusion in 20 frontier models. The best models achieved 68% accuracy at 500 instructions.

Gemini 2.5 Pro and o3 held near-perfect accuracy through at least 150 instructions. Claude 3.7 Sonnet and GPT-4.1 declined roughly linearly across the range.

The [peak around 150 to 200 instructions](https://arxiv.org/html/2507.11538v1#S4) reflected a preference for earlier instructions.

This benchmark establishes no safe threshold for coding tasks. The project chose the limits above.

### Why use markers

Counting `[Instruction]` markers gives the same result for the same file. Asking a model to identify rules can yield different counts on repeated runs.

---

## CRITICAL emphasis ratio

**Budget: ≤ 16% of [Instruction] count per file**

We estimated this limit from the three sources below. No one has measured it directly.

No published study directly measures how the share of emphasized instructions affects compliance. The estimate also rounds to a power of two.

### Anchor 1 - Pareto 80-20

A common management rule of thumb attributes about 80% of the value to 20% of the items.

Applied to priority rules, the heuristic suggests that about 20% should override others. The lower 16% limit leaves room for growth and discourages routine emphasis.

### Anchor 2 - Miller's 7 ± 2

Miller, *The Magical Number Seven, Plus or Minus Two: Some Limits on Our Capacity for Processing Information* (Psychological Review, 1956) - https://psychclassics.yorku.ca/Miller/

Human working memory holds about 7 ± 2 items. LLMs can attend to more items, but competing *priorities* pose a similar problem.

Competing CRITICAL rules make conflicts harder to resolve. The human memory comparison cannot establish a percentage for models.

### Anchor 3 - ConInstruct (2026) on conflict degradation

*ConInstruct: Evaluating LLMs on Conflict Detection and Resolution in Instructions* - arXiv:2511.14342 - https://arxiv.org/abs/2511.14342

When many instructions claim priority simultaneously, frontier LLMs cannot reliably detect or resolve the conflicts.

Models favor whichever rule stands out because of its timing, position or emphasis. Priority breaks ties only when few rules claim it.

### Why 16% and not 20%

- **Power-of-2** rounding (16 = 2⁴) makes the limit easy to remember and signals that someone chose it.
- The limit sits just below the **20% emphasis threshold** suggested by Pareto and general signal-processing principles.
- The margin leaves room for growth. A tight limit makes it easier to remove emphasis from rules that rarely need priority.

### Caveat - flagged for re-derivation when data lands

If a study isolates the effect of the emphasis ratio on instruction following, recalculate this budget using its results.

Until then, keep the 16% limit and cite the three sources above.
