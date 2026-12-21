# Decision log

Keep decisions in chronological order. The [spec](spec/FORMAT.md#functional-decisions-in-the-appendix) records functional choices. The [plan](plan/references/plan-task-details-and-decisions.md#decision-logs) adds context and consequences for technical choices.

## Entries

Give each decision its own collapsed `<details>` block. Summarize the choice in one line.

Use `__Chose__` for the approach and `__because__` for the reason. Under `__Discarded__`, name each alternative considered and explain why it lost.

## Approval and revisions

Draft entries are editable. The divider separates frozen decisions from later revisions.

```html
<!-- ── execution begins below; entries above are frozen, append-only below ── -->
```

Each revision below the divider is a new `DECISION (Task N)` entry. In its `__Supersedes__` reference, quote the first ~60 characters of the replaced entry and explain the change with `__because__`.
