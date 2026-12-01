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

- Exceed a target when the concrete benefit warrants another patch. Record the reason with each affected fix proposal.

- Use an `AI` note for an optional finding you defer. Quote the selection rule and explain why you are leaving the finding open.

  - Example: `[AI: Skip this rename because the only caller already explains the retry and other findings prevent errors.]`

The merge applies its existing report-level nit cap before the judge runs.
