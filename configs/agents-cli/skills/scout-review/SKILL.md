---
name: scout-review
description: "Review pending Scouts and write a verdict. Settlement updates the tasklist for a verified verdict. Use for /scout-review, 'turn my Scouts into findings', or the quality-gate Scout leg."
---

# Scout review

Review pending Scouts. Record actionable findings that serve the branch's goal in a verdict. Use the running CLI and its current session tasklist.

Apply [reviewer standards](../reviewer-standards/SKILL.md) before proposing a finding for the verdict.

## 1. Prepare the inputs

Reuse the current CLI, session ID, run directory, reviewed changes, intent, and Scout snapshot that quality-gate supplies. If the caller reports an empty snapshot, return that result.

For a standalone review, create a new scratchpad run directory. Prepare the base, reviewed changes, and intent with [prepare-review-context](../prepare-review-context/SKILL.md). Read [tasklist rules](../tasklist/SKILL.md) for the running CLI.

Export pending Scouts once. Use the session ID from the active CLI and specify its vendor explicitly.

```sh
python3 ~/unix-utils/configs/agents-cli/scripts/export-open-scouts.py \
  --vendor <claude-or-codex> <session-id> <run-dir>/open-scouts.md
```

- Exit 0 with a positive count means the snapshot is ready. A zero count means there are no pending Scouts.

- Exit 3 means the session lacks a tasklist. Report the missing source.

- Any other nonzero exit means export failed. Report the exit and stderr as a failed review.

## 2. Review the snapshot

For a standalone run, dispatch one fresh `reviewer` to review the prepared snapshot. In quality-gate, the assigned reviewer performs this step directly.

Use the prepared snapshot to judge which pending `[Scout]` tasks serve the reviewed change and turn those into findings.

The caller supplies the run directory, reviewed revision and diff, intent sources, and `<RUN_DIR>/open-scouts.md`. The snapshot holds one `## #<id> <subject>` section per pending Scout.

### Rules for the assigned reviewer

- Write only the two files under "Output". Never edit source files or spawn a nested reviewer.
  - You have no task tools. The main agent manages the tasklist. A second reviewer would add a level of delegation for an opinion nobody requested.

- Write both files in `<RUN_DIR>`, never in the current working directory (CWD).
  - An older `/address-verdicts` workflow searches CWD for `review_scouts*.md`. The `scout-leg_` prefix keeps your file out of that search.
  - Keep the file in `<RUN_DIR>` even if the merge falls back.

- Read the whole export file, never a summary of it.

### The binding rule

Apply the [scout routing rules](../task-standards/SKILL.md).

- **In-goal** Scouts serve the branch's goal. Verify origin before proposing a fix. A goal match alone grants no repair permission.

- **Off-goal** Scouts stay in the tasklist. Never include them in a findings report. The human judges them unless they ask otherwise.

### Classify each scout

Read the prepared review diff and supplied intent. Mark each exported Scout in-goal or off-goal.

- Mark a Scout **in-goal** if fixing it serves the branch's stated goal in the spec, plan or PR description.
  - A fix in a file the branch changes supports this classification but cannot justify it alone.

- Mark every other Scout **off-goal**.

- **When in doubt, off-goal.**
  - A wrong classification could put unrelated work into the verdict.

### Verify each in-goal scout

Compare the exact reviewed revision with the pinned base under identical conditions. Use the immediate PR parent for a stack. Record both revisions, inputs and results in the classification reason.

- For a new or worsened defect, write a finding limited to the regression.

- For an unchanged in-goal defect, keep the task pending. Write a `[Pre-Existing][scout]` finding for separate consideration under the gate's shared optional limit.

- If origin is uncertain, keep the task pending and omit the finding. Identify the missing evidence.

- If a verified fix explains why the issue stopped reproducing, omit the finding. List the Scout as in-goal and already fixed, with `path:line` evidence at the reviewed revision.

### Output

#### `<RUN_DIR>/scout-leg_<ts>.md`

The main agent merges this file. Use `date +%Y-%m-%d_%H:%M` for `<ts>`.

Start with `## Findings`. For each verified in-goal defect with known origin, write one finding using the [finding format](../../formats/finding/FORMAT.md). For code findings, include the `**Anchor**` line before the four body parts so the merged verdict retains the reviewed location.

- Use `[Recommended][scout]` for a regression or `[Recommended][Pre-Existing][scout]` for inherited behavior, substituting the assigned severity.

- Use the [review writer’s rubric](../write-review-report/SKILL.md) to choose `Important`, `Recommended` or `Nit` by finding type. Never choose by perceived severity.
  - A shared scale gives `/address-verdicts` the same severity threshold across all reviews in the merged file.

- Put `**Scout task**: #<id>` last, at column 0, after a blank line. The settlement planner uses it to match the live task.

- Never write `[scout #<id>]` in the heading. The apply scripts match tags as an exact set.

- Order findings by severity and start numbering at `### 1.`. The merge agent renumbers them.

- With no eligible finding, still write `## Findings`, then the line `No eligible findings among <N> pending scouts.`, with `<N>` the exported count.
  - An empty file triggers another dispatch.

- The caller's shared report validation checks finding bodies. When standalone, request validation of <RUN_DIR>/scout-leg_<ts>.md from [validate-review-report](../validate-review-report/SKILL.md) and report any failures.

#### `<RUN_DIR>/scout-classification.md`

Write one line for every exported Scout ID using `#<id> - in-goal|off-goal - <one-line reason>`.

For an already-fixed Scout, write `#<id> - in-goal, already fixed - <path:line at the reviewed revision that shows the fix>` and omit the finding.

The main agent reads this file for the final report and retains it for auditing. Never merge it or copy it into a findings report.

### Return

Return both file paths, the exported count, and the in-goal and off-goal counts.

## 3. Return the verdict

Verify that the worker supplied both the findings and the classification files. Report their paths and the exported, in-goal, and off-goal counts. A missing file is a failed review.

Leave existing Scout entries untouched during standalone review.

If asked to settle Scouts, use the verified merged verdict and matching Scout classifications. Follow [settlement](references/settle-merged-scouts.md) to update the tasklist and return task IDs with their final states.

## Flowchart (human-facing)

[Scout review flowchart](assets/flowchart.md) is for human readers. Do not load it during a run.
