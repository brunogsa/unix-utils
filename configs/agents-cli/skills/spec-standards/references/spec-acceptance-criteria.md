# User acceptance criteria in specs

Use [testable-acceptance-criteria](../../testable-acceptance-criteria/SKILL.md) for the shared format, EARS titles, scenarios, coverage inventories and proof entries.

Write user criteria as `#### UTAC-n: title`. Use the spec template's scenario and proof blocks. Omit a separate "How success is verified" section.

## Coverage checklists

Put the boundary and failure-category checklists under Coverage Checklists in the Appendix. Use the canonical coverage taxonomy in `test-standards` for both.

Give each corner case one boundary checklist row. Examples include empty/single/many/max-size/overflow, null/undefined/missing and boundary numbers.

Give each failure mode one failure-category checklist row. Examples include validation errors (4xx), downstream timeouts or 5xx responses, and partial failures.

Mark each row either `covered (<recap of the covering AC>)` or `N/A - <one-word reason>`.

Self-review fails if either checklist has missing or unevaluated rows.

For a trivial change such as a one-line config edit, or when a whole checklist is inapplicable, you may replace it with `**DECISION:** Skip <boundary|failure-category> checklist because <reason>`.
