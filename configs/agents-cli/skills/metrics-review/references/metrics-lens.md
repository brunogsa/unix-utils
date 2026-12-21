# Metrics Lens

Read the prepared report or the exact reason it is unavailable, the diff for the reviewed revisions, and the change coupling results. Use the layer map and proof logs when supplied.

Write only to the run directory. The coordinator sets up tools and runs measurements.

## 1. Read the measurement status

Use the prepared JSON for a numeric report. Include omitted measurements in the availability summary.

If the report is unavailable, write `<RUN_DIR>/verdict_metrics_<timestamp>.md` with the reviewed scope, reason, and change-coupling status.

Write the judge file below in both cases. Unmeasured values never count as passes.

## 2. Judge PR size and static performance

Report the full PR file count or its unavailability reason in the metrics verdict regardless of source measurement status. Above 32 files, explain what drives the count.

A Recommended `[metrics]` finding needs a specific split into independently reviewable changes or duplicated logic worth consolidating.

A large count may be justified by code connecting related components, files that group and re-export symbols, or related tests.

In the verdict, treat issues outside the incremental review patch as advice only.

Use the prepared diff to trace the affected code and estimate its likely workload. Flag performance problems the change introduces or makes significantly worse.

Cite the operation and the input size, rate, or resource lifetime that makes it costly.

### What to inspect

- Look for one database or API call per item when an existing batch interface can provide equivalent results.

- Look for a full-collection scan repeated for each item when an index built once would avoid repeated work.

- Check for synchronous I/O on busy request paths and large objects serialized all at once when streaming would help.

- Look for buffers, caches, listeners or subscriptions that keep growing without limits or cleanup.

- Check whether the change bypasses an existing cache or sends more work to another resource, such as a database or service.

### How to route findings

Report a performance finding only when the operation and workload support it. Send incorrect behavior under large inputs to correctness review.

Send architecture or naming suggestions to refactor-check. If a measured finding has the same root cause, add the performance evidence to that finding.

Base findings on inspection. Cite shared measurements when they establish the effect. Do not run a benchmark or a command from a PR checkout.

If the diff leaves workload or impact unclear, describe the uncertainty without claiming a measured regression.

For a distinct performance issue, write one `[metrics]` finding with no record key. Include change coupling only as advice in the rendered report. Leave it out of the reviewer’s findings.

## 3. Render numeric results

Apply [split-exception rules](split-exceptions.md) to any claimed exception before generating the report. Run the supplied renderer from the root of the reviewed worktree using the prepared report.

```sh
~/unix-utils/configs/agents-cli/scripts/render-metrics-verdict.py \
  --report <RUN_DIR>/metrics-report.json \
  [--exceptions <RUN_DIR>/metrics-exceptions.json] --out-dir <RUN_DIR>
```

Run the renderer only when numeric measurements exist. An exit code of 2 means the renderer failed. Add the coupling status to the final report through the coordinator, leaving numeric output untouched.

## 4. Rule measured records

- Check whether someone split a function into empty helpers or helpers called only once just to lower its score.

- Check coverage and CRAP records against each uncovered path and its triggering scenario. Preserve the record key when merging with a testing finding about the same missing behavior.

- Inspect every copy of duplicated code over the limit. Apply the code-standards rule for extracting helpers. Cite the record when a helper improves readability and gives readers less to remember.

- Violations of hard limits block the commit. These cover `dead_code`, `dependency_direction`, `unused_code`, `type_errors`, and function limits.
  - Confirm and cite each real violation. Never dismiss a real violation as acceptable.
  - Dismiss only a false positive, citing the reference or config line the tool missed.

- Review the advisory metrics `code_duplication`, `test_duplication`, `type_casts`, `mutation`, and `entangled_tests`.
  - Each gets a finding or a dismissal with the evidence that settles it.

- If any record reports a missing tool, crash or timeout, write a failing finding. Never count it as a pass.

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

- When dismissing a record, cite the evidence that makes a fix unnecessary. Leave decisions about proposed changes to declared limits or opt-outs to the human.

## 5. Return advisory observations

Return the coupling output and exit status unchanged. The coordinator reports them even when numerical measurement or judgment failed.

## 6. Judge file

Write `<RUN_DIR>/metrics-judge_<timestamp>.md` with a `## Findings` section. A result without findings says `No metrics findings.` beneath that heading.

Every applicable numeric record gets one finding or one dismissal. Use the [verdict format](../../write-review-verdict/SKILL.md) and list the record keys after the finding heading.

```markdown
### N. <farol> [<Severity>][metrics] <title>
**Record**: `<key>`, `<key>`
```

Write each dismissal under `## Dismissed records` as ``- `<key>`: <reason>``. Any supplied observation about the repository’s tooling may become a `[metrics][Harness]` finding.

Static findings and observations need a key only when a record in the prepared report supports them.

Return both verdict paths. The main session runs the record-coverage checker once per candidate judge file. If it fails, correct the judgment using the same numeric report.
