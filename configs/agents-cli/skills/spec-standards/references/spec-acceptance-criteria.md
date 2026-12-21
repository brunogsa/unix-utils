# User acceptance criteria in specs

Use [testable-acceptance-criteria](../../testable-acceptance-criteria/SKILL.md) for the shared format, EARS titles, scenarios, coverage inventories and proof entries.

Write user criteria as `#### UTAC-n: title`. Use the spec template's scenario and proof blocks. Omit a separate "How success is verified" section.

## Coverage checklists

Start with the common edge cases and failure modes in `test-standards`. Trace the workflow for every foreseeable corner case and failure, including those specific to this domain. Define the expected outcome for each applicable case in the acceptance criteria.

Under Coverage Checklists in the Appendix, give each corner case a boundary row and each failure mode a failure-category row. Include both the shared categories and the additional cases you found.

Mark each row either `covered (<recap of the covering AC>)` or `N/A - <one-word reason>`.

Fail self-review if either checklist omits a row or leaves one unchecked.

For a trivial change such as a one-line config edit, or when a whole checklist does not apply, you may replace it with `**DECISION:** Skip <boundary|failure-category> checklist because <reason>`.
