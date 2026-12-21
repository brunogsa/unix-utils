# Fix selection by risk tier

Fix valid Important findings by default. Check each candidate against the evidence and standards. Required gate repairs and missing planned tests follow their own rules outside these targets.

| Risk tier | Recommended fixes to aim for | Standalone Nit fixes to aim for |
|---|---:|---:|
| Low | 1 | 0 |
| Medium | 3 | 0 |
| High | 5 | 0 |

- Count findings resolved by the same patch as one fix at their highest severity.

- Record a separate decision for each finding the patch resolves.

- Rank remaining patches by the consequence of leaving the issue open, confidence in the finding, and the cost and risk of the smallest viable fix.

- Exceed a target when the concrete benefit warrants another patch. Record the reason with each affected fix proposal.

- Use an `AI` note for an optional finding you defer. Quote the selection rule and explain why you are leaving the finding open.

  - For example, `[AI: Skip this rename because the only caller already explains the retry and other findings prevent errors.]`

The merge limits the number of Nits in the report before the judge runs.
