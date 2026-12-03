# Metrics Lens

Read the prepared report or its precise unavailability reason, the pinned diff, and the change-coupling output. Use the layer map and proof logs when supplied. Write only to the run directory. The coordinator handles tool setup and measurement.

## 1. Read the measurement status

For a numeric report, use the prepared JSON. Carry its omitted measurements into the availability summary. If unavailable, write `<RUN_DIR>/verdict_metrics_<timestamp>.md` with the reviewed scope, reason, and change-coupling status. Write the judge file below in both cases. Unmeasured values never count as passes.

## 2. Judge PR size and static performance

Report the full PR file count or its unavailability reason in the metrics
verdict regardless of source measurement status. Above 32 files, explain
what drives the count. A Recommended `[metrics]` finding needs a specific
split into independently reviewable changes or duplicated logic worth
consolidating. Cohesive wiring, barrel exports, or related tests may justify
a large count. If the issue falls outside the incremental review patch,
keep it as an advisory observation in the verdict.

Follow [the static performance rubric](static-performance.md) against the prepared diff. Fold a performance issue into the corresponding measured finding when they have the same root cause. Otherwise write one `[metrics]` finding with no record key. Keep coupling advisory in the rendered report, out of the judge findings.

## 3. Render numeric results

Apply [split-exception rules](split-exceptions.md) to any claimed exception before rendering. From the reviewed worktree's top level, run the shipped renderer using the prepared report:

```sh
~/unix-utils/configs/ai-docs/agents-cli/scripts/render-metrics-verdict.py \
  --report <RUN_DIR>/metrics-report.json \
  [--exceptions <RUN_DIR>/metrics-exceptions.json] --out-dir <RUN_DIR>
```

Run the renderer only when numeric measurements exist. Exit 2 fails the render. Add the coupling status to the final report through the coordinator, leaving numeric output untouched.

## 4. Rule measured records

- Check claimed function splits for hollow or once-called helpers that only lower the measured score.

- Check coverage and CRAP records against each uncovered path and its triggering scenario. Preserve the record key when merging with a testing finding about the same missing behavior.

- Inspect each location of an over-limit clone. Apply code-standards' helper extraction rule and cite the record when extraction improves readability and cognitive load.

- Follow [metrics candidates](metrics-candidates.md) for dead-code and mutation records. A metric record about dead code supports the corresponding refactor finding when they identify the same defect.

- Dismiss a measured record with the evidence that made the proposed action unnecessary. Propose any change to a declared limit or opt-out for the human to decide.

## 5. Return advisory observations

Return the coupling output and exit status unchanged. The coordinator reports them even when numerical measurement or judgment failed.

## 6. Judge file

Write `<RUN_DIR>/metrics-judge_<timestamp>.md` with a `## Findings` section. A result without findings says `No metrics findings.` beneath that heading.

Every applicable numeric record gets one finding or one dismissal. Use the [verdict format](../../write-review-verdict/SKILL.md) and cite the record keys after the finding heading:

```markdown
### N. <farol> [<Severity>][metrics] <title>
**Record**: `<key>`, `<key>`
```

Write each dismissal under `## Dismissed records` as ``- `<key>`: <reason>``. Any prepared repo-harness observation may become a `[metrics][Harness]` finding. Static findings and observations need no key unless a key present in the prepared report supports them.

Return both verdict paths. Main runs the record-coverage checker once against each candidate judge file. If the check fails, correct the judgment using the same numeric report.
