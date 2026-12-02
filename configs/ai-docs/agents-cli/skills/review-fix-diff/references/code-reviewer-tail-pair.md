# Optional comment review tails

[address-ai-comments](../../address-ai-comments/SKILL.md) and [address-pr-comments](../../address-pr-comments/SKILL.md) call this report-only workflow when the user enables it.

Use [prepare-review-context](../../prepare-review-context/SKILL.md) to reuse the caller's supplied context. Report missing or mismatched inputs before dispatch.

When given only a batch range, prepare it once. Use the pinned starting commit for both base and comparison start. Use the supplied end commit, defaulting to HEAD. Include tracked uncommitted edits only when the caller selected the working-tree option. Supply the caller's resolved spec and plan when available.

Dispatch [refactor-check](../../refactor-check/SKILL.md), [correctness-review](../../correctness-review/SKILL.md), and [testing-review](../../testing-review/SKILL.md) in parallel. Give each assigned reviewer the shared context and an exact, timestamped verdict path. Use `verdict_refactor_*` for structure and `verdict_auto-review_*` with distinct suffixes for correctness and test quality. Keep the reports for human review.

Use the [leg contract](../../prepare-review-context/SKILL.md) for shared evidence, the output format, and read-only boundaries. Abort on an unauthorized mutation. If one reviewer fails, identify the missing report and summarize the usable results. Check findings once, merge duplicates in the summary, and apply only findings the user selects through [address-verdicts](../../address-verdicts/SKILL.md).

## Report-only preamble

Pass this preamble to each worker, substituting the exact path. [compare-plan-and-tests](../../compare-plan-and-tests/SKILL.md) also uses this with its own verdict format.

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
- Return a short final message: the report path, the finding count, and the
  single highest-priority finding, so the caller can triage from the file.

Violating any of the MUST NOT items aborts the whole run.
```

The installed reviewer write guard allows named verdicts and approved scratch artifacts. Give each worker the prepared inputs and the exact output path even when those paths are under the scratch directory.
