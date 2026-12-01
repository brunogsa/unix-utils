---
name: review-risk
description: "Rate a branch's risk tier (Low, Medium or High) from its whole diff and optional concern text; quality-gate, code-review-guide and create-pr read that tier. Triggers: 'risk tier', 'rate the risk', 'concern text'."
---

# Review Risk

Rate one branch's change as Low, Medium or High, and write the concern text line that goes with it. Every skill that shows or acts on a tier reads this one rating, so they never disagree.

The scale is adapted from the Low / Medium / High table in https://claude.dev/blog/solving-code-review-at-anthropic/. That blog's tiers set how many humans approve; here a tier sets how much the developer reads, and whether a prod-like end-to-end check is required.

## The scale

| Tier | Examples | Guide label | Effect |
|---|---|---|---|
| Low | Docs, copy, internal-only features, additive changes behind a flag | Baixo | the Low row of "Run count by tier" in the `quality-gate` skill |
| Medium | Ordinary product changes, and changes to sensitive areas such as caching, the auto-updater or system prompts | Médio | the Medium row of "Run count by tier" in the `quality-gate` skill |
| High | The highest-risk code: money, security boundaries, data loss (including migrations), shared infrastructure | Alto | the High row of "Run count by tier" in the `quality-gate` skill |

## Rating rules

- [Instruction] Rate over the whole branch diff against the base, never a re-review's new diff alone.
  - [Why] A small follow-up commit on top of a risky branch leaves the branch risky, so a new-diff rating would under-rate it.

- [Instruction] Judge the diff with a general sense of what is critical, and never read a per-repo sensitive-path list or config.
  - [Why] A repo with no such list must still get a tier, and a hand-kept list goes stale faster than the classifier's judgment.

- [Instruction] Weigh the diff, the coupling between the changed files and their callers, and the concern text together, and let the change set the tier, not the author.
  - [Why] Who wrote the change says nothing about what it can break.

- [Instruction] Score the scenarios that can still fail after the verified mitigations in [the rating rubric](references/rating-rubric.md).
  - [Why] Proof and rollout controls affect failure likelihood and recovery cost for the same change.

- [Instruction] Always return exactly one of `Low`, `Medium` or `High`.
  - [Why] A downstream skill maps the value to its label and run count, and any other word has no mapping.

## Concern text

Concern text is optional text the developer passes when running a review, such as "touches invoice totals".

- [Instruction] Read concern text as context for the rating and never let it force a tier.
  - [Why] A developer's note can be wrong in either direction; the diff stays the evidence.
  - [Example] A docs-only change with the concern "touches invoice totals" stays Low. A High diff with the concern "cosmetic only" stays High.

- [Instruction] Treat empty or whitespace-only concern text as no concern text.
  - [Why] A stray space must not count as a new concern and trigger a re-rating.

- [Instruction] Compare concern text after trimming leading and trailing whitespace.
  - [Why] " touches invoice totals " and "touches invoice totals" are one concern, so either keeps the stored tier.

- [Instruction] Keep non-ASCII concern text exactly as typed, rate with it, and hand it on unchanged to whoever stamps it.
  - [Why] "não mexer no cálculo" loses its meaning if an accent is dropped or replaced, and the stamp is read back later.

## When to rate and re-rate

The caller names the risk-tier file. An explicit new run computes the
[evidence basis](references/rating-rubric.md#evidence-basis) before checking
the rating. A caller and its consumers share that rating for the run.

- [Instruction] Write the rating using `risk-tier-file.py write` with the full SHA, optional concern, evidence basis and reasons.
  - [Why] The gate and renderer must use the same pre-review judgment.

- [Instruction] Check the stored rating using `risk-tier-file.py check` with the full SHA, optional concern and evidence basis.
  - [Why] A different commit, concern or evidence can change the tier.

- [Instruction] Re-rate on exit 1.
  - [Why] The file cannot establish the rating for the inputs requested.

- [Instruction] Pin the selected rating for the duration of a review run.
  - [Why] Review output cannot reduce the proof depth for the run that produced it.

## Failure and missing rating

- [Instruction] Rate the tier from the diff alone when the repo has no sensitive-path config, and do not fail the run.
  - [Why] The rating never depended on such a config, so its absence is the normal case.

- [Instruction] Treat the PR as High when the rating is missing, failed, or returns nothing for 30 minutes.
  - [Why] Defaulting to Low would skip review on exactly the runs where the rater broke.

- [Instruction] Treat a rating outside Low, Medium and High, such as "Critical" or the PT-BR "Médio", as failed, so the PR is treated as High.
  - [Why] Guessing masks a broken rater. An invalid English tier makes `write` exit 2 without storing it.

- [Instruction] Show High in the create-pr risk section when its own re-rating fails.
  - [Why] A failed re-rating leaves no tier to show, and Low would skip review where the rater broke.

- [Instruction] Show High in the guide when its own re-rating fails, and say the tier is High because the rating failed.
  - [Why] The reader then knows the High is a default and not a judgment.

## Readers

- `quality-gate`, `code-review-guide` and `create-pr` reuse the caller\'s pinned rating or check a new basis before rating.
