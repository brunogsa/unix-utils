# User acceptance criteria in specs

Use [testable-acceptance-criteria](../../testable-acceptance-criteria/SKILL.md) for the shared format, EARS titles, scenarios, coverage inventories and proof entries.

Write user criteria as `#### UTAC-n: title`. Use the spec template's scenario and proof blocks. Omit a separate "How success is verified" section.

## Coverage checklists

In the Appendix, put the boundary and failure-category checklists under Coverage Checklists. Use the `test-standards` coverage categories for both.

Give each corner case its own boundary checklist row. Include cases such as empty, single, many, maximum size, overflow, null, undefined, missing values and numeric boundaries.

Give each failure mode its own failure-category checklist row. Examples include 4xx validation errors, downstream timeouts or 5xx responses, and partial failures.

Mark each row either `covered (<recap of the covering AC>)` or `N/A - <one-word reason>`.

Fail self-review if either checklist has missing or unevaluated rows.

For a trivial change such as a one-line config edit, or if an entire checklist is inapplicable, you may replace that checklist with `**DECISION:** Skip <boundary|failure-category> checklist because <reason>`.
