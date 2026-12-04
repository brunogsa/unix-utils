---
name: validate-review-verdict
description: Check a Markdown review verdict or a JSON array of routed findings and return diagnostics. Reads the supplied artifact without changing the review or its inputs.
user-invocable: false
---

# Validate a review verdict

Accept the existing verdict path or a routed findings JSON path. Use the public [finding contract](../write-review-verdict/SKILL.md) for the requested variant.

Run the shared harness command to check finding prose for hard wraps and validate authored JSON code blocks:

```sh
python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/review-verdict/check-finding-bodies.py <verdict.md>
python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/review-verdict/check-finding-bodies.py --format-only <verdict-with-its-own-layout.md>
python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/review-verdict/check-finding-bodies.py --findings-json <findings.json>
```

The verdict mode also checks each code finding's **Anchor** line and any **Fix anchor** line. Pass `--today YYYY-MM-DD` to pin the day the dated legacy forms expire.

Use one input mode per invocation. Routed JSON is an array of objects containing string `path` and `body` fields. Report each diagnostic and the exit status: 0 for accepted bodies, 1 for violations, 2 for unusable input.

Use `--format-only` for standalone planned-test and posted-thread verdicts with their own layout. In merged reports, `[test-sdd]` findings receive formatting checks and retain their planned-test layout.

Check planned-test bodies against the planned-test variant, including its literal titles and required fields.

For posted-thread verdicts, check the pinned head, thread identity, quoted history and mark boundaries against the posted-thread variant. Return the artifact path and diagnostics, identifying any field whose source evidence was unavailable.

The [flowchart](assets/flowchart.md) shows the input and return paths for human review.
