# Fix selection by risk tier

Fix valid Important findings by default. Apply the evidence and standards
checks to every candidate. Resolve required gate repairs and missing planned
tests through their existing rules, outside these targets.

| Risk tier | Recommended fixes to aim for | Standalone Nit fixes to aim for |
|---|---:|---:|
| Low | 1 | 0 |
| Medium | 3 | 0 |
| High | 5 | 0 |

- Count findings resolved by the same patch as one fix at their highest severity.

- Rule each finding the patch resolves so each receives an outcome.

- Rank the remaining patches by the consequence of leaving the issue open,
  confidence in the finding, and the cost and risk of the smallest viable fix.

- Exceed a target when the concrete benefit warrants another patch. Record the
  reason in each affected Fix ruling. Every Fix applies.

- Use Skip for an optional finding you defer. Quote the applicable selection
  rule and describe the fix you considered and why you are leaving it open.

  - Example: `**Standards check**: Skip - "Rank the remaining patches by the consequence of leaving the issue open"; considered fix: rename the retry helper, which would improve readability in one caller`

The merge applies its existing report-level nit cap before the judge runs.
