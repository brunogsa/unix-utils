# Research - instruction-count and CRITICAL-emphasis budgets

Citations behind the adherence numbers: CLAUDE.md at most 100 `[Instruction]` markers, the `*-standards` total at most 200, and at most a 16% CRITICAL ratio per file.

These limits govern how many rules a file may contain. See [`research-claudemd-budgets.md`](research-claudemd-budgets.md) for the separate CLAUDE.md line and word limits.

[`research.md`](research.md) indexes all three files and carries the summary table.

## Instruction-count budgets

**Budgets: CLAUDE.md ≤ 100 [Instruction], `*-standards` total ≤ 200 [Instruction]**

The two limits divide the prompt budget between always-loaded and on-demand rules. Both sit below the published 500-instruction adherence ceiling.

Measured instructions and declared allocations each have a limit of 200.

The combined 300 leaves room for 200 more instructions from repo-level CLAUDE.md, ad hoc rules and changes in marker counts.

### Jaroslawicz et al. 2026 - 500-instruction ceiling

*How Many Instructions Can LLMs Follow at Once?* - arXiv:2507.11538 - https://arxiv.org/abs/2507.11538

IFScale benchmark, 500 keyword-inclusion instructions across 20 frontier models. Headline results:
- Best frontier models drop to **68% accuracy at 500 instructions**.
- Claude-Sonnet-class models follow a **linear-decay** pattern starting around 150-200 instructions.
- Earlier instructions retain stronger adherence than later ones (recency bias on the tail).

The 500 ceiling is the absolute upper bound; beyond it, adherence collapses for every model in the benchmark. Our split keeps the cross-file load at or below that line.

### Why the 100 / 200 split (and not the full 500)

- **CLAUDE.md ≤ 100**. These principles load every time and compete for space in the system prompt.
  - Limiting them to 100, half the original 200-line ceiling, reserves space for rules that apply across domains. Put domain-specific rules in a skill.

- ***-standards ≤ 200**. This covers lazy-loaded skills such as `code-`, `test-`, `doc-`, `debug-`, and `commit-standards`.
  - Loading skills only when needed allows more instructions per load than CLAUDE.md. A shared limit keeps the combined count below the point where adherence declines.

- **Why not budget the full 500?** IFScale shows that adherence has already declined by 500 instructions.
  - Reserving 200 instructions leaves room for repo-level CLAUDE.md, ad hoc rules and marker drift.

The checker enforces the two limits independently.
- The report identifies which limit the file or skills exceeded.
- Nobody needs to maintain a separate combined total.
- Spare capacity in one group cannot increase the limit for the other.

### Why deterministic markers, not LLM judgment

Counting [Instruction] markers with `grep`/`awk` takes milliseconds and gives consistent results. LLM counts vary, take longer and consume part of the instruction budget under review.

---

## CRITICAL emphasis ratio

**Budget: ≤ 16% of [Instruction] count per file**

We chose this limit by reasoning from the three sources below. It remains unmeasured.

No published study directly relates the ratio of emphasis tokens to instruction count to adherence. The estimate also uses rounding to a power of two.

### Anchor 1 - Pareto 80-20

Long-established management heuristic: ~20% of items drive ~80% of value.

Applied to priority rules, the heuristic suggests that about 20% should override others. The lower 16% limit leaves room for growth and discourages routine emphasis.

### Anchor 2 - Miller's 7 ± 2

Miller, *The Magical Number Seven, Plus or Minus Two: Some Limits on Our Capacity for Processing Information* (Psychological Review, 1956) - https://psychclassics.yorku.ca/Miller/

Human working memory caps near 7 ± 2 items. LLMs have wider attention but the same shape applies to *priority* items in conflict.

Competing CRITICAL rules make conflicts harder to resolve. At 16%, about 200 CLAUDE.md instructions would allow 32 CRITICAL items. The combined 300 would allow about 48.

Both counts exceed the cognitive limit. The comparison supports limiting emphasis without establishing an exact number.

### Anchor 3 - ConInstruct (2026) on conflict degradation

*ConInstruct: Evaluating LLMs on Conflict Detection and Resolution in Instructions* - arXiv:2511.14342 - https://arxiv.org/abs/2511.14342

When many instructions claim priority simultaneously, frontier LLMs cannot reliably detect or resolve the conflicts.

They default to whichever rule has higher salience (recency, position, emphasis). A small priority subset preserves the tiebreaker function; a large one defeats it.

### Why 16% and not 20%

- **Power-of-2** rounding (16 = 2⁴) - keeps the budget cleanly memorable and signals it's a chosen line, not a measured one.
- Sits just below the **20% emphasis cliff** suggested by Pareto and general signal-processing principles.
- Leaves a margin against gradual creep - when the budget is tight, demoting a "soft critical" stays easy.

### Caveat - flagged for re-derivation when data lands

If a study isolates the effect of the emphasis ratio on instruction following, recalculate this budget using its results.

Until then, keep the 16% limit and cite the three sources above.
