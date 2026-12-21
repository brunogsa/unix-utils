# Evidence-aware risk

Rate the full PR diff against its base. A docs-only change that affects neither runtime nor harness behavior is Low.

For other changes, describe each failure scenario and score its likelihood and consequences.

| Score | Likelihood after verified mitigations | Consequence with available recovery |
| --- | --- | --- |
| 1 | Simple code with few interactions or strong evidence covering both success and failure | Contained and readily reversible |
| 2 | Several interactions, complex logic, unclear behavior or missing evidence | Disruption requiring operator action or coordinated rollback |
| 3 | Failures remain plausible because code paths depend on one another, are complex or lack verification | Broad disruption, hard-to-repair writes, or difficult or unproven recovery |

- Assess likelihood using the full PR file count from [metrics-review](../../metrics-review/SKILL.md), dependencies between components, change history, foundational code, CRAP scores where measured and tests you verified.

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
