# Metrics Lens

Read the report or its unavailability reason, pinned diff and change coupling results. Use any supplied layer map and proof logs.

Write only in the run directory. The coordinator handles tooling and measurement.

## 1. Read the measurement status

Report numeric results from the prepared JSON. List omitted measurements in the availability summary.

If unavailable, write scope, reason and change-coupling status to `<RUN_DIR>/review_metrics_<timestamp>.md`.

Always write the judge file. Unmeasured values never pass.

## 2. Judge PR size and static performance

Always report the full PR file count or explain its absence, even without source measurements. Explain counts above 32.

A Recommended `[metrics]` finding needs a specific independently reviewable split or duplication worth consolidating.

Related tests, integration code and re-exports can justify large counts.

Keep issues outside the incremental patch advisory.

Trace the prepared diff and estimate workload. Flag new or substantially worse performance problems.

Cite the operation and relevant input size, frequency or resource lifetime.

### What to inspect

- Per-item database or API calls with an equivalent batch interface.

- Repeated full scans that a single index could replace.

- Synchronous I/O on busy request paths or large objects serialized together where streaming would help.

- Buffers, caches, listeners or subscriptions growing without limits or cleanup.

- Bypassed caches or extra load on other resources such as a database or service.

### How to route findings

Require evidence of the operation and workload. Route incorrect behavior on large inputs to correctness review.

Route architecture and naming to refactor-check. Attach performance evidence to any measured finding with the same cause.

Inspect code and cite relevant shared measurements. Never benchmark or run commands from a PR checkout.

Describe uncertain workload or impact without claiming a measured regression.

Give each distinct performance issue one `[metrics]` finding without a record key. Keep change coupling advisory, only in the rendered report.

## 3. Render numeric results

Apply [split-exception rules](split-exceptions.md) to claimed exceptions first. Run the supplied renderer on the prepared report from the reviewed worktree root.

```sh
~/unix-utils/configs/agents-cli/scripts/render-metrics-verdict.py \
  --report <RUN_DIR>/metrics-report.json \
  [--exceptions <RUN_DIR>/metrics-exceptions.json] --out-dir <RUN_DIR>
```

Render only numeric measurements. Exit 2 means failure. Have the coordinator add coupling status to the final report without changing numeric output.

## 4. Rule measured records

- Check for empty or single-use helpers extracted solely to lower a function's score.

- Check coverage and CRAP against each uncovered path and trigger. Preserve the key when merging into a matching testing finding.

- Inspect every over-limit duplicate. Apply code-standards to helper extraction. Cite the record when a helper improves readability and reduces what readers must remember.

- Violations of hard limits block the commit. These cover `dead_code`, `dependency_direction`, `unused_code`, `type_errors`, and function limits.
  - Confirm and cite each real violation. Never dismiss a real violation as acceptable.
  - Dismiss only a false positive, citing the reference or config line the tool missed.

- Review the advisory metrics `code_duplication`, `test_duplication`, `type_casts`, `mutation`, and `entangled_tests`.
  - Each gets a finding or a dismissal with the evidence that settles it.

- Report missing tools, crashes and timeouts as failures.

- For `dead_code` (hard), follow [metrics candidates](metrics-candidates.md) to confirm no caller exists.
  - Always report confirmed dead code as a finding. If a refactor finding names the same symbol, use the record as evidence for it.

- For `dependency_direction` (hard), identify the cycle or layer violation. Name the importing file, the imported file, and the rule the import breaks.
  - Confirm the import exists in the diff. Cite both `path:line` locations and the layer map entry.

- For `unused_code` (hard), identify the unused import, variable, parameter, or export.
  - Confirm it with a repo-wide grep. Cite the symbol's `path:line` and the grep.

- For `type_errors` (hard), confirm the changed code caused the type error and quote the checker’s error line verbatim.

- For `type_casts` (soft), look for casts or ways to bypass type checks (`as`, `any`, `# type: ignore`, `cast()`).
  - Judge whether a type guard or a corrected type removes it. Cite the cast's `path:line` and the value's source type.

- For `test_duplication` (soft), look for repeated code across test cases.
  - Judge whether a table-driven test or shared fixture reads better than the repeated setup. Cite both copies.

- For `entangled_tests` (soft), look for tests that check unrelated behaviors or depend on state from another test.
  - Judge whether a failure would still name one behavior. Cite the test name and the unrelated assertions.

- For `mutation` (soft), follow [metrics candidates](metrics-candidates.md) for surviving mutants.
  - Distinguish tests skipped by policy from work skipped for lack of time. Neither warrants a failing mutation finding.
  - List the ranges skipped for lack of time from `mutants_not_run`, with reasons and estimates when available. Exclude them from findings and dismissals for surviving mutants.

  - Running out of the allotted time leaves the measurement incomplete and warrants only an advisory note. Genuine tool failures and missing required coverage still fail.

- Justify every dismissal with evidence. Only the human decides changes to declared limits or opt-outs.

## 5. Return advisory observations

Return coupling output and exit status unchanged. The coordinator reports both even if measurement or judgment fails.

## 6. Judge file

Write `<RUN_DIR>/metrics-judge_<timestamp>.md` with a `## Findings` section. A result without findings says `No metrics findings.` beneath that heading.

Give each applicable numeric record one finding or dismissal. Follow the [finding format](../../../formats/finding/FORMAT.md). List record keys after the heading.

```markdown
### N. <farol> [<Severity>][metrics] <title>
**Record**: `<key>`, `<key>`
```

Write each dismissal under `## Dismissed records` as ``- `<key>`: <reason>``. Any supplied observation about the repository’s tooling may become a `[metrics][Harness]` finding.

Static findings and observations need keys only for matching records in the report.

Return both verdict paths. The main session checks record coverage once per candidate judge file. Correct failures against the same numeric report.
