# Fix selection by risk tier

Apply the caller's repair permissions first. Record the evidence and decision for every ID, including deferrals. Severity alone never makes a repair required.

| Risk tier | Maximum optional patches per run | Standalone Nit patches |
|---|---:|---:|
| Low | 1 | 0 |
| Medium | 3 | 0 |
| High | 5 | 0 |
| Unknown | 0 | 0 |

## Classify each patch

- Exempt only `required` repairs with independent evidence. Cite a mandatory check failure, confirmed blocking regression or required planned test.

- Spend the shared optional allowance on new or worsened defects first (`regression`), then unchanged in-goal defects on the pinned base (`inherited`). Defer standalone Nits.
  - Rank each group by impact, confidence and repair risk.

- Count one patch per common cause. Give all its IDs the same key and kind. Verify incidental fixes under `required` when a mandatory patch resolves them.
  - Split independent changes even when they share a commit.

Keep one ledger across the entire run, including rechecks and retries. Retain dispatched patches, decisions, verification and review history. Reuse stable IDs for the same evidence. Map renumbered headings to those IDs and allocate fresh positive IDs for collisions. Hold conflicting revisions until reconciled.

## Check every dispatch

Before marking and before each repair dispatch, run the [budget checker](../scripts/check-fix-budget.py) from the quality-gate directory.

```sh
python3 scripts/check-fix-budget.py --tier <tier> --selection <file> --selected-ids <file>
```

- For `--selection`, write a JSON array with one row per selected verdict ID, including prior dispatches. Use positive integers, stable nonblank keys without outer whitespace and one kind per patch.

  `[{"id":7,"patch":"restore totals","kind":"regression"}]`

- Independently rebuild `--selected-ids` from dispatch history, effective marks, explicit required selections and separate inherited approvals. Write each positive integer once, one per line. Use an empty file for `[]`.

Exit 0 validates only the budget and matching inputs. Exit 1 exceeds the limit. Exit 2 means invalid input. Save both files and the result for each attempt. On any failure follow [proposal rejection](fix-judge.md#validate-and-mark). Never exceed the cap.
