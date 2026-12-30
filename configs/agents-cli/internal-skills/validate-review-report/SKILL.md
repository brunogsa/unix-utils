---
name: validate-review-report
description: Check a Markdown review report or a JSON array of routed findings and return diagnostics. Reads the supplied artifact without changing the review or its inputs.
user-invocable: false
---

# Validate a review report

Accept the path to an existing report or a JSON file of findings prepared for GitHub review. Check the [report layout](../../formats/review-report.md) and [finding format](../../formats/finding/FORMAT.md).

Use the shared command to check for line breaks within paragraphs and validate JSON code blocks the reviewer wrote.

```sh
python3 ~/unix-utils/configs/agents-cli/scripts/review-verdict/check-finding-bodies.py <report.md>
python3 ~/unix-utils/configs/agents-cli/scripts/review-verdict/check-finding-bodies.py --format-only <report-with-its-own-layout.md>
python3 ~/unix-utils/configs/agents-cli/scripts/review-verdict/check-finding-bodies.py --findings-json <findings.json>
```

The default Markdown mode also checks each code finding's **Anchor** line and any **Fix anchor** line. Pass `--today YYYY-MM-DD` to pin the day the dated legacy forms expire.

Use one input mode per invocation. Routed JSON is an array of objects with string `path` and `body` fields.

Report each diagnostic and the exit status. Exit 0 means the findings passed the checks, 1 means violations and 2 means unusable input.

Use `--format-only` for standalone planned-test and posted-thread reports with their own layout. In merged reports, `[test-sdd]` findings receive formatting checks and retain their planned-test layout.

Check planned-test bodies against the planned-test variant, including its literal titles and required fields.

For posted-thread reports, check the exact head commit, thread identity, quoted history and mark boundaries against the posted-thread format.

Return the file path and diagnostics. Identify fields that lacked source evidence.

The [flowchart](assets/flowchart.md) shows the input and return paths for human review.
