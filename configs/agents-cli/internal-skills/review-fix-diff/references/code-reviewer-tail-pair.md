# Optional reviews of the fix diff

Read the caller's saved [review choices](../SKILL.md#review-choices). If `selected_reviews` is empty, return before preparing the diff.

Use [prepare-review-context](../../../skills/prepare-review-context/SKILL.md) to reuse the caller's supplied context. Report missing or mismatched inputs before dispatch.

If the caller supplies only a batch range, prepare it once. Use the pinned starting commit for both base and comparison start. Default the end commit to HEAD.

Include tracked uncommitted edits only if the caller selected the working-tree option. Supply the caller's resolved spec and plan when available.

If `testing` is selected, request assertion evidence only from [testing-review](../../../skills/testing-review/SKILL.md) once for the pinned diff. Pass the result or failure to the testing reviewer.

Use [shared dispatch](../../../skills/dispatch-and-verify-agent/SKILL.md) and [reviewer standards](../../../skills/reviewer-standards/SKILL.md) with a separate `single` assignment. Pin the saved keys and measured diff. Save one pending round before parallel discovery, one fresh background `reviewer` per selected key. Skip every declined key.

| Key | Review skill |
|---|---|
| `correctness` | [correctness-review](../../../skills/correctness-review/SKILL.md) |
| `testing` | [testing-review](../../../skills/testing-review/SKILL.md) |
| `refactor` | [refactor-check](../../../skills/refactor-check/SKILL.md) |

Give each reviewer the shared context and an exact, timestamped verdict path.

Use `review_refactor_*` for `refactor`. Use `review_auto-review_*` with distinct suffixes for `correctness` and `testing`. Keep the reports for human review.

Follow the [review rules](../../../skills/prepare-review-context/SKILL.md) for shared evidence, report format and permitted changes. Abort if anyone makes an unauthorized change.

Reuse validation results for correctness and testing. The coordinator runs [validate-review-report](../../../skills/validate-review-report/SKILL.md) on the refactor report.

Release discovery workers. Independently confirm each new or disputed candidate once across reports. Retain IDs, reasons, duplicates and advisory results. Keep failed or missing reports and confirmations incomplete.

Resume missing results in place. Return usable evidence and gaps without reopening the mandatory assignment, authorizing repairs or dispatching another report round.

Return the reports to the caller. A Yes authorizes only the review.

## Report-only preamble

Give each reviewer this preamble with the exact verdict path. [compare-plan-and-tests](../../../skills/compare-plan-and-tests/SKILL.md) uses the same preamble with its own verdict format.

```
REPORT-ONLY MODE - STRICT CONTRACT

Your assigned verdict file is the only output you write.

YOU MUST NOT:
- Run `git commit`, `git push`, or any state-mutating git command.
- Use the Edit, Write, or MultiEdit tools on ANY file EXCEPT the single
  report file whose path is given to you below - never touch the reviewed
  source or any other file.
- Apply, fix, or suggest-and-then-apply any finding.
- Spawn nested subagents.

YOU MUST:
- Read the supplied review scope and apply your assigned rubric only.
- Write your COMPLETE findings - every finding with file:line evidence, no
  summarizing or truncation - to your assigned verdict file: <VERDICT_PATH>.
- Follow the assigned review skill's return format. If it does not specify one, return the report path, finding count and highest-priority finding.

Violating any of the MUST NOT items aborts the whole run.
```

The installed reviewer write guard allows reviewers to write named verdict files and approved scratch files. Give each worker the prepared inputs and exact output path, even in the scratch directory.
