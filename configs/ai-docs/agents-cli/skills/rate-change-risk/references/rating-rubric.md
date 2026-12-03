# Evidence-aware risk

Rate the whole PR diff against its base. A docs-only change that affects
neither runtime nor harness behavior is Low. For other changes, describe
the failure scenarios, then score each on two axes.

| Score | Likelihood after verified mitigations | Consequence with available recovery |
| --- | --- | --- |
| 1 | Straightforward path with few interactions or strong evidence covering its main and failure paths | Contained and readily reversible |
| 2 | Several interactions, meaningful complexity, or an unresolved behavior or proof gap | Disruption requiring operator action or coordinated rollback |
| 3 | Plausible failures remain across coupled, complex, or poorly verified paths | Broad disruption, hard-to-repair writes, or difficult or unproven recovery |

- For likelihood, use the [full PR file count](../../metrics-review/SKILL.md#prepare-a-full-pr-file-count)
  with actual coupling, change history, foundational code, CRAP where measured,
  and verified tests. A small, cohesive diff can make a failure less likely.
  With a large diff, inspect whether the count reflects interacting behaviors
  or supporting changes such as fixtures, wiring, and tests. Explain when
  size changes a scenario's likelihood.

- Credit a feature flag only where its effective setting contains the
  scenario. Credit rollback only when documented steps recover the
  affected behavior or data. A clear description helps confirm those
  mechanisms. Missing measurements or proof give no mitigation credit.

- Compute each scenario tier with
  `risk-tier-file.py score --likelihood <1-3> --consequence <1-3>`.
  The highest scenario tier is the PR tier. Explain the scenario driving
  it, the missing evidence, and the cost of failure and recovery.

Adding an optional diagnostic field is a Low-risk scenario when you verify that no current consumer reads it and existing behavior is preserved. Score the rest of the diff to determine the PR tier.

## Evidence basis

At a new run, collect the available evidence before choosing proof depth.
Create a sorted list of the base SHA and dated, verifiable inputs used in
the rating. Include the proof artifact content hashes or run IDs and
outcomes, the full PR file count or its unavailability, applicable metrics,
and the descriptions or instructions that establish flag and rollback
behavior. Omit timestamps that only indicate
when the inputs were fetched. Hash that list with SHA-256 and pass the
digest as `--basis` to both `check` and `write`. A legacy file without a
basis is re-rated on the first new run.

Share this file unchanged across the caller and its review consumers.
The gate must never justify its depth with a result it has yet to produce.
If a rating fails, write High with the current basis and the failure reason. Reuse that
fallback for all consumers in the run. A later run can rate new evidence without changing
the proof already agreed for the delivery.
