# Research - instruction-count and CRITICAL-emphasis budgets

CLAUDE.md allows up to 100 `[Instruction]` markers. The `*-standards` total allows up to 200. Each file may mark up to 16% of its instructions CRITICAL.

These limits govern how many rules a file may contain. See [`research-claudemd-budgets.md`](research-claudemd-budgets.md) for the separate CLAUDE.md line and word limits.

[`research.md`](research.md) links to all three files and summarizes the limits in a table.

## Instruction-count budgets

**Budgets: CLAUDE.md ≤ 100 [Instruction], `*-standards` total ≤ 200 [Instruction]**

The limits divide space between rules that always load and rules loaded on demand. Both stay below the published ceiling of 500 instructions.

The checker limits both the actual instruction count and the sum of declared budgets to 200 each.

The combined 300 leaves room for 200 more instructions from repo-level CLAUDE.md, ad hoc rules and changes in marker counts.

### Jaroslawicz et al. 2026 - 500-instruction ceiling

*How Many Instructions Can LLMs Follow at Once?* - arXiv:2507.11538 - https://arxiv.org/abs/2507.11538

IFScale tested 20 frontier models with 500 instructions requiring specific keywords.
- Best frontier models drop to **68% accuracy at 500 instructions**.
- Claude-Sonnet-class models show a **linear decline** in accuracy starting around 150-200 instructions.
- Models follow earlier instructions more reliably than later ones, with a recency bias at the end.

Above 500 instructions, every model in the benchmark struggles to follow the rules. The split keeps the combined count across files at or below that ceiling.

### Why the 100 / 200 split (and not the full 500)

- **CLAUDE.md ≤ 100**. These principles load every time and compete for space in the system prompt.
  - Limiting them to 100, half the original 200-line ceiling, reserves space for rules that apply across domains. Put domain-specific rules in a skill.

- ***-standards ≤ 200**. This covers skills loaded only when needed, such as `code-`, `test-`, `doc-`, `debug-`, and `commit-standards`.
  - Loading skills only when needed allows more instructions per load than CLAUDE.md. A shared limit keeps the combined count below the point where adherence declines.

- **Why not budget the full 500?** IFScale shows that adherence has already declined by 500 instructions.
  - Reserving 200 instructions leaves room for repo-level CLAUDE.md, extra rules for specific tasks and changes in marker counts.

The checker enforces the two limits independently.
- The report identifies which limit the file or skills exceeded.
- Nobody needs to maintain a separate combined total.
- Spare capacity in one group cannot increase the limit for the other.

### Why deterministic markers, not LLM judgment

Counting [Instruction] markers with `grep`/`awk` takes milliseconds and gives consistent results. LLM counts vary, take longer and consume part of the instruction budget under review.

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

Competing CRITICAL rules make conflicts harder to resolve. At 16%, about 200 CLAUDE.md instructions would allow 32 CRITICAL items. The combined 300 would allow about 48.

Both counts exceed the cognitive limit. The comparison supports limiting emphasis without establishing an exact number.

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
