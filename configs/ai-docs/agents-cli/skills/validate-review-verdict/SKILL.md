---
name: validate-review-verdict
description: Check a Markdown review verdict or a JSON array of routed findings and return diagnostics. Reads the supplied artifact without changing the review or its inputs.
user-invocable: false
---

# Validate a review verdict

Accept the existing verdict path or a routed findings JSON path. Use the public [finding contract](../write-review-verdict/SKILL.md) for the requested variant.

For a standalone planned-test report or posted-thread verdict, check its variant below. For a standard or merged review, or a JSON file of routed GitHub bodies, run the shared harness command:

```sh
python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/review-verdict/check-finding-bodies.py <verdict.md>
python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/review-verdict/check-finding-bodies.py --findings-json <findings.json>
```

Use one input mode per invocation. Routed JSON is an array of objects containing string `path` and `body` fields. Report each diagnostic and the exit status: 0 for accepted bodies, 1 for violations, 2 for unusable input.

The Markdown checker exempts `[test-sdd]` bodies in merged reports. Check those bodies and standalone planned-test reports against the planned-test variant, including its literal titles and required fields.

For posted-thread verdicts, check the pinned head, thread identity, quoted history and mark boundaries against the posted-thread variant. Return the artifact path and diagnostics, identifying any field whose source evidence was unavailable.

The [flowchart](assets/flowchart.md) shows the input and return paths for human review.
