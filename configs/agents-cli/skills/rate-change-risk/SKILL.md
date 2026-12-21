---
name: rate-change-risk
description: "Rate a change as Low, Medium or High using its full diff and optional concern. Writes a reusable rating for the reviewed commit. Triggers: 'risk tier', 'rate the risk', 'concern text'."
---

# Rate change risk

Rate the branch as Low, Medium or High and write the accompanying concern text line. All skills that display or use the tier read this rating.

The [Anthropic scale](https://claude.dev/blog/solving-code-review-at-anthropic/) sets the number of human approvals for Low, Medium and High risk.

Here the tier determines how much the developer reads and whether the change requires an end-to-end check in a production-like environment.

## Risk tiers

| Tier | Examples | Guide label | Effect |
|---|---|---|---|
| Low | Docs, copy, internal-only features, additive changes behind a flag | Baixo | the Low proof requirements in `proof-standards` |
| Medium | Ordinary product changes, and changes to sensitive areas such as caching, the auto-updater or system prompts | Médio | the Medium proof requirements in `proof-standards` |
| High | Code that handles money, enforces security boundaries, risks data loss (including migrations) or affects shared infrastructure | Alto | the High proof requirements in `proof-standards` |

## Scope and safeguards

- [Instruction] Rate the full branch diff against the base, including on re-review.
  - [Why] Rating only a small follow-up commit can hide risk in the rest of the branch.

- [Instruction] Judge which parts of the diff are critical without relying on a repository-specific sensitivity list.
  - [Why] Manual lists can go stale, and repositories without one still need a rating.

- [Instruction] Consider the diff, how the changed files interact with callers and the concern text together. Exclude the author's identity from the rating.
  - [Why] Who wrote the change says nothing about what it can break.

- [Instruction] Use [the rating rubric](#scoring-failure-scenarios) to score what can still go wrong after accounting for safeguards you verified.
  - [Why] Proof and rollout controls affect how likely a failure is and what recovery costs.

- [Instruction] Always return exactly one of `Low`, `Medium` or `High`.
  - [Why] Downstream skills can map only these three values to a label and proof requirements.

## Scoring failure scenarios

The [rating tool](scripts/risk-tier-file.py) scores scenarios and checks saved ratings. Its [tests](scripts/tests/) cover both operations.

Rate the full PR diff against its base. A docs-only change that affects neither runtime nor harness behavior is Low.

For other changes, describe each failure scenario and score its likelihood and consequences.

| Score | Likelihood after verified mitigations | Consequence with available recovery |
| --- | --- | --- |
| 1 | Simple code with few interactions or strong evidence covering both success and failure | Contained and readily reversible |
| 2 | Several interactions, complex logic, unclear behavior or missing evidence | Disruption requiring operator action or coordinated rollback |
| 3 | Failures remain plausible because code paths depend on one another, are complex or lack verification | Broad disruption, hard-to-repair writes, or difficult or unproven recovery |

- Assess likelihood using the full PR file count from [metrics-review](../metrics-review/SKILL.md), dependencies between components, change history, foundational code, CRAP scores where measured and tests you verified.

  Small, focused changes can make failure less likely. In large diffs, distinguish interacting behaviors from supporting fixtures, setup and tests. Explain when size changes the likelihood of failure.

- Count a feature flag only if its actual setting limits the failure. Count rollback only if the documented steps restore the affected behavior or data.

  A clear description helps verify these safeguards. Never lower the risk rating for safeguards without measurements or proof.

- Compute each scenario tier with `risk-tier-file.py score --likelihood <1-3> --consequence <1-3>`. Use the highest tier for the PR.

  Explain the scenario behind that tier, missing evidence and the cost of failure and recovery.

An optional diagnostic field is Low risk if you verify that no current consumer reads it and behavior stays the same.

Score the rest of the diff to determine the PR tier.

## Evidence basis

At the start of a run, collect evidence before deciding how much proof to require. Create a sorted list of the base SHA and dated, verifiable inputs used in the rating.

Include hashes of proof files or run IDs and outcomes, the full PR file count (or note its absence), relevant metrics and documentation of flag and rollback behavior.

Omit timestamps that only show when you fetched the inputs. Hash the list with SHA-256 and pass the digest as `--basis` to both `check` and `write`.

If an older file lacks an evidence basis, rate the change again on the first new run. The caller and all reviewers share the file unchanged.

Never use an expected review result to decide how much evidence that review must require.

If a rating fails, write High with the current basis and failure reason. Reuse that fallback for every consumer in the run.

A later run can rate new evidence without changing the proof already agreed for the delivery.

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

The caller names the risk-tier file. On each explicit new run, compute the [evidence basis](#evidence-basis) before checking the rating. Every skill in the run uses that same rating.

- [Instruction] Write the rating using `risk-tier-file.py write` with the full SHA, optional concern, evidence basis and reasons.
  - [Why] The review check and the tool that displays the result must use the same initial rating.

- [Instruction] Check the stored rating using `risk-tier-file.py check` with the full SHA, optional concern and evidence basis.
  - [Why] A different commit, concern or evidence can change the tier.

- [Instruction] Re-rate on exit 1.
  - [Why] The stored rating does not cover the requested inputs.

- [Instruction] Keep the chosen rating fixed throughout the review run.
  - [Why] A review cannot use its own results to justify requiring less evidence.

## Missing or failed ratings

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

## Skills that reuse the rating

- `quality-gate`, `code-review-guide` and `create-pr` reuse the rating fixed for this run or check the new evidence basis before rating again.
