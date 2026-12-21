# Union merge - two-tier match and algorithm

In both waves, `consistency-shard-orchestrator` reads this file once all 3 children report back (D20). Children only emit the `[KEY]` line specified in SKILL.md.

## Two tiers, one union

The orchestrator keeps every BLOCKING finding, even if only one child reports it. Both tiers remove duplicates so each defect appears once.

In tier 1, compare the `[KEY]` lines using the exact rules below.

In tier 2, the orchestrator reads and compares the text of findings still unmatched after tier 1.

## Tier 1: match key

**Match key = `(section-group, primary-file, cited-lines)`.** Two findings match if and only if the first two fields agree and the cited lines overlap.

Compare only the key. Children can assign different confidence levels or word their headers and diffs differently.

- `section-group` uses the §Heuristics number (1-8). Group sections 1 and 2 under `1-2` at merge time because their definitions overlap.

- `primary-file` is the alphabetically first in-scope file in the finding *body*. Ignore paths in the header.
  - For multi-file findings, take the first in-scope file alphabetically.
  - Only if no path in the body falls within scope, sort all paths in the body lexicographically and take the first.
  - If a finding cites both a file within scope and AGENTS.md outside it, choose the file within scope.
    - Otherwise the order children quote files can give the same finding two keys.

- `cited-lines` lists the line numbers the finding cites in `primary-file`. Each child uses the `[KEY]` format in SKILL.md.
  - Two sets overlap if any line in one is within ±3 lines of any line in the other. One child might cite `[Why]` instead of `[Instruction]`.

  - Children may cite different subsets of one conflict. Requiring equal sets would leave duplicate findings.

  - Children once used the surrounding `##` heading as an `anchor`, but they sometimes spelled that heading differently.
    - One defect keyed `subagent-flow-opt-in` by one child and `Subagent flow (opt-in)` by another (observed 2026-07-25) - spelling drift alone split it into two keys.

  - Line numbers identify the defect more precisely than a heading that covers several rules.
  - All 3 children read the same files at the same revision. Never rerun a merge against an edited file.

## Tier 1: algorithm

1. Run `grep '^\[KEY\]'` on each child report to list that child’s keys.

2. Group sections 1 and 2 under `1-2`. Strip any stray `:<line>` suffix from the path and parse `lines=` into a set of integers.

3. Group the cleaned keys by `(section-group, primary-file)`. Merge overlapping sets of lines within each group, including indirect matches. Report one finding per cluster.
   - If A overlaps B and B overlaps C under the ±3 rule, merge all three even if A and C do not overlap directly.
   - This limits the overlap check to findings that share both a section group and a file.

## Tier 2: orchestrator judgment on bodies

Tier 1 groups findings before testing line overlap. Reports of the same defect under different section groups or primary files never reach that test.

For each finding still unmatched after tier 1, compare its body with every unmatched finding from the other two reports.

Merge findings only when they identify the same rules, files and behavior. Keep each unmatched finding separate.

**Worked example (2026-08-08 run).** Children 1 and 3 flagged `skills/refactor/SKILL.md:11,136,140`: the skill claims it "never edits code," while `agents/refactor.md` makes "Load the refactor skill" step 1 and applies edits at step 3.

Child 1 filed it under §1 Contradictions; child 3 filed it under §7 Term consistency - tier 1's bucketing means groups `1-2` and `7` never meet.

Without tier 2, the same defect would appear twice in the report, once per section.

Reading both bodies, the orchestrator sees the same rule, file, and behavior, and merges them into one finding.

## GUARD: same defect only, never proximity

**CRITICAL:** In tier 2, merge only reports of the SAME DEFECT. Never merge different rules just because they share a file or heading.

This exact failure happened here: a broad `### TaskList discipline` heading once fused a `:184`/`:301` finding with a `:316`/`:372` one into a single finding, emitting the wrong body and losing the other defect (observed 2026-07-25).

Line numbers prevent this error for identical keys in tier 1. In tier 2, "same file" or "same heading" alone cannot establish "same defect."

Before merging any pair in tier 2, compare it with both examples. Merge cases like the refactor example and keep cases like the TaskList example separate.

## Cross-section rendering

For each key retained in either tier, use the body from the child with the HIGHEST confidence. Break ties by choosing the lexicographically first child.

Re-number kept findings as `<section>.<index>` per §Lifecycle step 6, restarting at `.1` within each section.

When merging across sections, use the section of the chosen body. This applies to `1-2` keys and tier 2 matches. Never combine section labels.

Remove every `[KEY]` line before returning the merged report. Readers no longer need the keys.

## Union vs. false positives

Keep findings even if only one child reported them. Keep false positives repeated by all children too. Filtering comes after the merge.

The `--auto` judge filters findings in [auto review](auto-review.md). In report mode the human decides.

If a finding persists across fixes and reruns, include this note in the report.

> "Finding survived repeated rounds - likely a false positive. Tighten the heuristic wording or raise the confidence threshold, not just re-run."
