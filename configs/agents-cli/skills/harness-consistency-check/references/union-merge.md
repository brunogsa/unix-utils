# Union merge - two-tier match and algorithm

In both waves, `consistency-shard-orchestrator` reads this file once all 3 children report back (D20). Children only emit the `[KEY]` line specified in SKILL.md.

## Two tiers, one union

The orchestrator keeps every BLOCKING finding any child reports. The two tiers only deduplicate, so one defect found by 2 or 3 children appears once.

Tier 1 uses the `[KEY]` line for deterministic matching.

Tier 2 requires the orchestrator to compare the bodies of findings that tier 1 leaves unmatched.

## Tier 1: match key

**Match key = `(section-group, primary-file, cited-lines)`.** Two findings match exactly when their first two fields agree and their line sets overlap.

Compare only the key. Children can assign different confidence levels or word their headers and diffs differently.

- `section-group` uses the §Heuristics number (1-8). Group sections 1 and 2 under `1-2` at merge time because their definitions overlap.

- `primary-file` is the alphabetically first in-scope file in the finding *body*. Ignore paths in the header.
  - For multi-file findings, take the first in-scope file alphabetically.
  - Fall back to the lexicographically lowest path overall only when no body path is in scope.
  - If a finding cites both a scope file and AGENTS.md outside the scope, choose the scope file.
    - Otherwise the order children quote files can give the same finding two keys.

- `cited-lines` - the line numbers the finding cites in `primary-file`, emitted by the children per SKILL.md's `[KEY]` spec.
  - Sets overlap when any line in one falls within ±3 of any line in the other. This accommodates a child citing `[Why]` instead of `[Instruction]`.

  - Children may cite different subsets of one conflict. Requiring equal sets would leave duplicate findings.

  - This field replaced an enclosing-`##`-heading `anchor`, which failed to hold even within one section.
    - One defect keyed `subagent-flow-opt-in` by one child and `Subagent flow (opt-in)` by another (observed 2026-07-25) - spelling drift alone split it into two keys.

  - Line numbers identify the defect more precisely than a heading that covers several rules.
  - All 3 children read the same static tree. Never rerun a merge against an edited file.

## Tier 1: algorithm

1. `grep '^\[KEY\]'` over each child report → list of keys per child.

2. Group sections 1 and 2 under `1-2`. Strip any stray `:<line>` suffix from the path and parse `lines=` into a set of integers.

3. Group normalized keys by `(section-group, primary-file)`. Within each group, merge line sets transitively using the ±3 overlap rule. Report one finding per cluster.
   - This limits the overlap check to findings that share both a section group and a file.

## Tier 2: orchestrator judgment on bodies

Tier 1 groups findings before testing line overlap. Reports of the same defect under different section groups or primary files never reach that test.

For every finding still a singleton after tier 1, read its body against every other singleton from the other two reports.

Merge singletons only when they identify the same rules, files and behavior. Keep each unmatched singleton as a separate finding.

**Worked example (2026-08-08 run).** Children 1 and 3 flagged `skills/refactor/SKILL.md:11,136,140`: the skill claims it "never edits code," while `agents/refactor.md` makes "Load the refactor skill" step 1 and applies edits at step 3.

Child 1 filed it under §1 Contradictions; child 3 filed it under §7 Term consistency - tier 1's bucketing means groups `1-2` and `7` never meet.

Without tier 2, the same defect would appear twice in the report, once per section.

Reading both bodies, the orchestrator sees the same rule, file, and behavior, and merges them into one finding.

## GUARD: same defect only, never proximity

**CRITICAL:** tier 2 merges on the SAME DEFECT, never on mere proximity. Two findings about different rules in the same file, or under the same heading, are NOT a match.

This exact failure happened here: a broad `### TaskList discipline` heading once fused a `:184`/`:301` finding with a `:316`/`:372` one into a single finding, emitting the wrong body and losing the other defect (observed 2026-07-25).

Line numbers prevent this error for identical keys in tier 1. In tier 2, "same file" or "same heading" alone cannot establish "same defect."

Treat the refactor example above as the positive case, and this one as the negative, before merging any tier-2 pair.

## Cross-section rendering

For each key retained in either tier, use the body from the child with the HIGHEST confidence. Break ties by choosing the lexicographically first child.

Re-number kept findings as `<section>.<index>` per §Lifecycle step 6, restarting at `.1` within each section.

Use the winning body's section for all cross-section merges, including `1-2` keys and tier 2 matches. Never combine section labels.

Strip every `[KEY]` line before returning the merged report. Readers do not need deduplication keys.

## Union vs. false positives

Keep both findings from a single sample and false positives repeated across all samples. The merge filters neither.

The `--auto` judge filters findings in [auto review](auto-review.md). In report mode the human decides.

If a finding persists across fixes and reruns, include this note in the report.

> "Finding survived repeated rounds - likely a false positive. Tighten the heuristic wording or raise the confidence threshold, not just re-run."
