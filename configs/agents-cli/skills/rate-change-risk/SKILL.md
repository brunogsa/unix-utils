---
name: rate-change-risk
description: "Rate a change as Low, Medium or High using its full diff and optional concern. Writes a reusable rating for the reviewed commit. Triggers: 'risk tier', 'rate the risk', 'concern text'."
---

# Rate change risk

Assess the full branch once. Share the confirmed tier and concern text or the failed assessment and its cause with every consumer.

Apply [reviewer standards](../reviewer-standards/SKILL.md) to findings that inform the rating. Always assess the full branch for risk.

Use [likelihood and impact](https://csrc.nist.gov/glossary/term/risk) to assess each failure scenario. [Anthropic](https://claude.dev/blog/solving-code-review-at-anthropic/) varies review depth by change risk. The scores, thresholds and checks below are local policy.

## Scoring failure scenarios

Assess the full branch diff against its base, including on re-review. Trace changed behavior through callers. Use repository sensitivity lists and developer concerns as leads. Exclude the author's identity.

For each scenario, name the input or event, trace the failure path and identify who experiences which effect. Cite evidence at the reviewed revision for both scores. Count a flag only where its setting limits exposure and a rollback only where it restores behavior or data.

| Score | Likelihood after verified safeguards | Consequence with available recovery |
| --- | --- | --- |
| 1 | Verified safeguards prevent or isolate the trigger under ordinary conditions | Contained effect that the affected person can readily reverse |
| 2 | A specific credible trigger can bypass the safeguards under identified conditions | Recovery requires operator intervention or coordinated rollback |
| 3 | A realistic failure has been demonstrated or the ordinary path is expected to fail | Widespread disruption or recovery that requires costly repairs or cannot restore lost data |

Use size, complexity, interactions, history, metrics and missing tests to locate paths worth checking. Each score needs evidence about the path itself. If evidence cannot support either score, report the [assessment failure](#missing-or-failed-ratings).

Run the [rating tool](scripts/risk-tier-file.py) with `score --likelihood <1-3> --consequence <1-3>` per scenario. The [tests](scripts/tests/) cover scoring and reuse. Take the highest tier. Apply repository defaults and caps. Record any cap alongside the calculated result.

For docs alone, assign Low when you verify that runtime and harness behavior stay the same. Cite the diff and the checks that establish this in `--reason`.

## Risk tiers

Keep every agreed check and the [category minimums](../proof-standards/SKILL.md). The product of the two scores determines the tier.

| Tier | Product | Guide label | Require 7/7 immediately after deployment? |
|---|---|---|---|
| Low | 1 or 2 | Baixo | No |
| Medium | 3 or 4 | Médio | Only when `Prod check after deploy: yes` |
| High | 6 or 9 | Alto | Yes |

For example, verify that an optional diagnostic field has no current readers and removal restores the previous output. That scenario scores 1 × 1. Score the rest of the diff separately.

## Evidence basis

Before choosing proof requirements, sort the base SHA, the literal `failure-scenarios-v2` and dated, verifiable rating inputs. The version invalidates old assessments, including cached failure defaults.

Include proof hashes or run IDs and outcomes, full PR file count or its absence, relevant metrics, flag settings and recovery instructions. Omit fetch timestamps. Hash the list with SHA-256 and pass the digest as `--basis` to both `check` and `write`.

Keep the rating fixed for everyone in the run. Expected review outcomes cannot determine their own evidence requirements. A later run may assess new evidence while preserving agreed proof.

## Concern text

Concern text is optional text the developer passes when running a review, such as "touches invoice totals".

- Read concern text as context for the rating and never let it force a tier.
  - The developer may overstate or understate the risk. The diff provides the evidence.
  - Example. A verified prose-only change stays Low even with the concern "touches invoice totals". A High diff with the concern "cosmetic only" stays High.

- Treat empty or whitespace-only concern text as no concern text.
  - A stray space must not count as a new concern and trigger a re-rating.

- Compare concern text after trimming leading and trailing whitespace.
  - " touches invoice totals " and "touches invoice totals" are one concern, so either keeps the stored tier.

- Use non-ASCII concern text exactly as typed. Pass it unchanged to the caller that records it with the rating.
  - Changing an accent in "não mexer no cálculo" can change how a later reader understands the concern.

## When to rate and re-rate

The caller names the risk-tier file. On each explicit new run, compute the [evidence basis](#evidence-basis) before checking the rating. Every skill in the run uses that same rating.

- Supply at least one nonblank `--reason` to `risk-tier-file.py write` with the full SHA, optional concern, tier and evidence basis.
  - Cite paths and lines, tests or run IDs for the trigger, likelihood score, effect, consequence score, reversibility and recovery cost. Identify missing evidence.
  - The review check and the tool that displays the result must use the same initial rating.

- Run `risk-tier-file.py check` with the full SHA, optional concern and evidence basis. The tool checks for nonblank reasons. Inspect their substance before accepting the rating.
  - A different commit, concern or evidence can change the tier.

- Re-rate on exit 1.
  - The stored rating does not cover the requested inputs.

- Keep the chosen rating fixed throughout the review run.
  - A review cannot use its own results to justify requiring less evidence.

## Missing or failed ratings

If assessment fails, produces no rating within 30 minutes or returns an invalid tier, report `Unknown` and record the cause for this run. Only successful assessments belong in the three-tier file. Retry on a new run.

Keep the deepest review, required proof, mandatory production verification and draft policy. A failed assessment authorizes zero optional fixes and no mutation testing. Hold delivery if mandatory verification remains incomplete.

Give PR and guide consumers the failure reason and `--risk Unknown`. Display `Não avaliado` with the cause so readers can distinguish a failed assessment from a measured risk.
