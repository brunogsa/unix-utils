# Evidence-aware risk

Rate the full PR diff against its base. A docs-only change that affects neither runtime nor harness behavior is Low.

For other changes, describe each failure scenario and score its likelihood and consequences.

| Score | Likelihood after verified mitigations | Consequence with available recovery |
| --- | --- | --- |
| 1 | Straightforward path with few interactions or strong evidence covering its main and failure paths | Contained and readily reversible |
| 2 | Several interactions, meaningful complexity, or an unresolved behavior or proof gap | Disruption requiring operator action or coordinated rollback |
| 3 | Plausible failures remain across coupled, complex, or poorly verified paths | Broad disruption, hard-to-repair writes, or difficult or unproven recovery |

- Assess likelihood using the full PR file count from [metrics-review](../../metrics-review/SKILL.md), actual coupling, change history, foundational code, CRAP where measured and verified tests.

  A small, cohesive diff can reduce likelihood. In large diffs, distinguish interacting behaviors from supporting fixtures, wiring and tests. Explain when size changes a scenario's likelihood.

- Credit a feature flag only if its effective setting contains the scenario. Credit rollback only if documented steps recover the affected behavior or data.

  A clear description helps confirm these controls. Give no mitigation credit for missing measurements or proof.

- Compute each scenario tier with `risk-tier-file.py score --likelihood <1-3> --consequence <1-3>`. Use the highest tier for the PR.

  Explain the scenario behind that tier, missing evidence and the cost of failure and recovery.

An optional diagnostic field is Low risk if you verify that no current consumer reads it and behavior stays the same.

Score the rest of the diff to determine the PR tier.

## Evidence basis

At the start of a run, collect evidence before choosing proof depth. Create a sorted list of the base SHA and dated, verifiable inputs used in the rating.

Include proof artifact content hashes or run IDs and outcomes, the full PR file count or its unavailability, applicable metrics and the descriptions or instructions establishing flag and rollback behavior.

Omit timestamps that only show when you fetched the inputs. Hash the list with SHA-256 and pass the digest as `--basis` to both `check` and `write`.

Re-rate a legacy file without a basis on the first new run. Share the file unchanged across the caller and review consumers.

The gate must never justify its depth with a result it has yet to produce.

If a rating fails, write High with the current basis and failure reason. Reuse that fallback for every consumer in the run.

A later run can rate new evidence without changing the proof already agreed for the delivery.
