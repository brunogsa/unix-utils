---
name: rate-change-risk
description: "Rate a change as Low, Medium or High using its full diff and optional concern. Writes a reusable rating for the reviewed commit. Triggers: 'risk tier', 'rate the risk', 'concern text'."
---

# Rate change risk

Rate the branch as Low, Medium or High and write the accompanying concern text line. All skills that display or use the tier read this rating.

The [Anthropic scale](https://claude.dev/blog/solving-code-review-at-anthropic/) sets the number of human approvals for Low, Medium and High risk.

Here the tier determines how much the developer reads and whether the change requires an end-to-end check in a production-like environment.

## The scale

| Tier | Examples | Guide label | Effect |
|---|---|---|---|
| Low | Docs, copy, internal-only features, additive changes behind a flag | Baixo | the Low proof requirements in `proof-standards` |
| Medium | Ordinary product changes, and changes to sensitive areas such as caching, the auto-updater or system prompts | Médio | the Medium proof requirements in `proof-standards` |
| High | Code that handles money, enforces security boundaries, risks data loss (including migrations) or affects shared infrastructure | Alto | the High proof requirements in `proof-standards` |

## Rating rules

- [Instruction] Rate the full branch diff against the base, including on re-review.
  - [Why] Rating only a small follow-up commit can hide risk in the rest of the branch.

- [Instruction] Judge which parts of the diff are critical without relying on a repository-specific sensitivity list.
  - [Why] Manual lists can go stale, and repositories without one still need a rating.

- [Instruction] Consider the diff, how the changed files interact with callers and the concern text together. Exclude the author's identity from the rating.
  - [Why] Who wrote the change says nothing about what it can break.

- [Instruction] Use [the rating rubric](references/rating-rubric.md) to score what can still go wrong after accounting for safeguards you verified.
  - [Why] Proof and rollout controls affect how likely a failure is and what recovery costs.

- [Instruction] Always return exactly one of `Low`, `Medium` or `High`.
  - [Why] Downstream skills can map only these three values to a label and proof requirements.

## Concern text

Concern text is optional text the developer passes when running a review, such as "touches invoice totals".

- [Instruction] Read concern text as context for the rating and never let it force a tier.
  - [Why] The developer may overstate or understate the risk. The diff provides the evidence.
  - [Example] A docs-only change with the concern "touches invoice totals" stays Low. A High diff with the concern "cosmetic only" stays High.

- [Instruction] Treat empty or whitespace-only concern text as no concern text.
  - [Why] A stray space must not count as a new concern and trigger a re-rating.

- [Instruction] Compare concern text after trimming leading and trailing whitespace.
  - [Why] " touches invoice totals " and "touches invoice totals" are one concern, so either keeps the stored tier.

- [Instruction] Use non-ASCII concern text exactly as typed. Pass it unchanged to the caller that records it with the rating.
  - [Why] Changing an accent in "não mexer no cálculo" can change how a later reader understands the concern.

## When to rate and re-rate

The caller names the risk-tier file. On each explicit new run, compute the [evidence basis](references/rating-rubric.md#evidence-basis) before checking the rating. Every skill in the run uses that same rating.

- [Instruction] Write the rating using `risk-tier-file.py write` with the full SHA, optional concern, evidence basis and reasons.
  - [Why] The review check and the tool that displays the result must use the same initial rating.

- [Instruction] Check the stored rating using `risk-tier-file.py check` with the full SHA, optional concern and evidence basis.
  - [Why] A different commit, concern or evidence can change the tier.

- [Instruction] Re-rate on exit 1.
  - [Why] The stored rating does not cover the requested inputs.

- [Instruction] Keep the chosen rating fixed throughout the review run.
  - [Why] A review cannot use its own results to justify requiring less evidence.

## Failure and missing rating

- [Instruction] Rate the tier from the diff and available evidence when the repo has no sensitivity list.
  - [Why] A sensitivity list is optional and may be missing even when the evidence supports a rating.

- [Instruction] Treat the PR as High when the rating is missing, failed, or returns nothing for 30 minutes.
  - [Why] Defaulting to Low would skip review when the rater failed.

- [Instruction] If the rating falls outside Low, Medium and High, treat it as a failure and the PR as High. This includes "Critical" and the PT-BR "Médio".
  - [Why] Guessing hides a failed rating. An invalid English tier makes `write` exit 2 without storing it.

- [Instruction] Show High in the create-pr risk section when its own re-rating fails.
  - [Why] A failed re-rating leaves no tier to show, and Low would skip review where the rater broke.

- [Instruction] If the guide's own re-rating fails, show High and explain that the failure caused the High rating.
  - [Why] Readers can distinguish the fallback from an assessment of the change.

## Readers

- `quality-gate`, `code-review-guide` and `create-pr` reuse the rating fixed for this run or check the new evidence basis before rating again.
