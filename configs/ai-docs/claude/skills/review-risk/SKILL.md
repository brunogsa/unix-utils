---
name: review-risk
description: "Rate a branch's risk tier (Low, Medium or High) from its whole diff and optional concern text, the one tier quality-gate, code-review-guide and create-pr read. Triggers: 'risk tier', 'rate the risk', 'concern text', quality-gate or the guide needing a tier."
---

# Review Risk

Rate one branch's change as Low, Medium or High, and write the concern text line that goes with it. Every skill that shows or acts on a tier reads this one rating, so they never disagree.

The scale is adapted from the Low / Medium / High table in https://claude.dev/blog/solving-code-review-at-anthropic/. That blog's tiers set how many humans approve; here a tier sets the default run count, how much the developer reads, and whether a prod-like end-to-end check is required.

## The scale

| Tier | Examples | Guide label | Effect |
|---|---|---|---|
| Low | Docs, copy, internal-only features, additive changes behind a flag | Baixo | 1 run; the developer reads the evidence and the risk section only |
| Medium | Ordinary product changes, and changes to sensitive areas such as caching, the auto-updater or system prompts | Médio | between Low and High, per the "Run count by tier" section of the `quality-gate` skill |
| High | The highest-risk code: money, security boundaries, data loss (including migrations), shared infrastructure | Alto | 3 runs, a read list of at most 4 files, and the prod-like end-to-end requirement |

## Rating rules

- [Instruction] Rate over the whole branch diff against the base, never a re-review's new diff alone.
  - [Why] A small follow-up commit on top of a risky branch leaves the branch risky, so a new-diff rating would under-rate it.

- [Instruction] Judge the diff with a general sense of what is critical, and never read a per-repo sensitive-path list or config.
  - [Why] A repo with no such list must still get a tier, and a hand-kept list goes stale faster than the classifier's judgment.

- [Instruction] Weigh the diff, the coupling between the changed files and their callers, and the concern text together, and let the change set the tier, not the author.
  - [Why] Who wrote the change says nothing about what it can break.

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
  - [Why] " touches invoice totals " and "touches invoice totals" are the same concern, so a re-run with either keeps the stored tier.

- [Instruction] Keep non-ASCII concern text exactly as typed, rate with it, and hand it on unchanged to whoever stamps it.
  - [Why] "não mexer no cálculo" loses its meaning if an accent is dropped or replaced, and the stamp is read back later.

## When to rate and re-rate

- [Instruction] Rate once per reviewed commit and concern text, and store the tier with that commit's stamp.
  - [Why] create-pr and code-review-guide then show the stored tier without paying for a second rating.

- [Instruction] Re-rate when quality-gate runs again on a reviewed commit with different concern text, and let the new tier replace the stored one.
  - [Why] The concern text is an input, so a changed input can change the answer, and stale tiers would mislead the guide and the PR page.

- [Instruction] Never re-rate from create-pr or code-review-guide; they read the stored tier only.
  - [Why] Two raters on one commit can disagree, which is the failure this skill exists to prevent.

## Failure and missing rating

- [Instruction] Rate the tier from the diff alone when the repo has no sensitive-path config, and do not fail the run.
  - [Why] The rating never depended on such a config, so its absence is the normal case.

- [Instruction] Treat the PR as High when the rating is missing, failed, or returns nothing for 30 minutes.
  - [Why] An unrated change must get the most review, because defaulting to Low would skip review on exactly the runs where the rater broke.

- [Instruction] Treat a rating outside Low, Medium and High, such as "Critical" or the PT-BR "Médio", as failed, so the PR is treated as High.
  - [Why] The rater returns the English scale word only, and a near-match guessed into a tier hides a broken rater.

- [Instruction] Show High, with no re-rating, when a stamped commit has no stored tier.
  - [Why] A missing tier means the rating never returned, and re-rating in a reader would hide that.

- [Instruction] Say the tier is High because no commit is stamped yet when a guide runs on a branch with no stamped commit.
  - [Why] The reader then knows the High is a default and not a judgment.

## Readers

- quality-gate runs the rating and stores the tier with the commit's stamp.
- code-review-guide shows the stored tier under its PT-BR label (Baixo, Médio or Alto).
- create-pr shows the same stored tier on the PR page.
