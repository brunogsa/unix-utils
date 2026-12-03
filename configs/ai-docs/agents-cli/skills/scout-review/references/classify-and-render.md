# Classify and render

Use the prepared snapshot to judge which pending `[Scout]` tasks serve the reviewed change and turn those into findings.

The caller supplies the run directory, reviewed revision and diff, intent sources, and `<RUN_DIR>/open-scouts.md`. The snapshot holds one `## #<id> <subject>` section per pending Scout.

## Rules

- You are report-only: write only the 2 files under "Output", never edit a source file, and never spawn a nested reviewer.
  - Reason: you have no task tools, so the tasklist stays main's to change, and a nested reviewer spends a spawn-depth level on a second opinion nobody asked for.

- Write both files in `<RUN_DIR>`, never in CWD.
  - Reason: `/address-verdicts` globs `verdict_scouts*.md` in CWD for an older workflow, and the `scout-leg_` prefix keeps it out of that glob.
  - On a merge fallback the file stays in `<RUN_DIR>`, never moved to CWD.

- Read the whole export file, never a summary of it.

## The binding rule

Apply the [scout routing rules](../../route-session-discoveries/SKILL.md).

- **In-goal** (serves this branch's goal): a `[scout]` finding if the issue still reproduces. Quality-gate may settle the task after verifying its merged verdict.
  - The LLM judge may rule on it and apply it, even on auto-solve.

- **Off-goal**: never in any findings report. Its task stays in the tasklist, and the human judges it unless the human asks otherwise.

## Classify each scout

Read the prepared review diff and supplied intent. Mark each exported Scout in-goal or off-goal.

- **In-goal**: fixing it serves the branch's stated goal, taken from the spec, the plan or the PR description.
  - The fix touching a file the branch changes is supporting evidence, never enough alone.
  - Reason: a scout in a touched file may still be unrelated work, and an in-goal call is auto-applied.

- **Off-goal**: everything else.

- **When in doubt, off-goal.**
  - Reason: a wrong in-goal call is auto-applied and its task deleted, while a wrong off-goal call only waits for the human.

## Verify each in-goal scout

Read the code the Scout names at the pinned reviewed revision before writing its finding.

- It still reproduces: write a finding.

- It no longer reproduces: write no finding. List it as in-goal and already fixed, with the `path:line` evidence at the reviewed revision.

## Output

### `<RUN_DIR>/scout-leg_<ts>.md`

The source file main merges. `<ts>` is `date +%Y-%m-%d_%H:%M`.

```markdown
## Findings

### 1. 🟡 [Recommended][scout] `path:start_line-line`

**🟡 [Recommended]**

<one-sentence summary>

**Suggestion**

<fix>

**Trade-off of not doing it**

- [-] <cost>
- [+] <benefit>

**Scout task**: #<id>
```

- One finding per in-goal Scout that still reproduces, in the four-part body of the [verdict format](../../write-review-verdict/SKILL.md), with the lens tag `[scout]` after the severity tag.

- Tag each finding `Important`, `Recommended` or `Nit` by its kind, per the severity tag rule in the template above, never by felt severity.
  - [Why] The same scale on every lens keeps `/address-verdicts`' floor comparable across the merged file.

- Put the `**Scout task**: #<id>` line last, at column 0, after a blank line. Main reads it to delete the task, so never write the id in any other shape.

- Never write `[scout #<id>]` in the heading: the apply scripts match tags as an exact set.

- Number from `### 1.`, ordered by severity; main's merge agent renumbers.

- With no in-goal scout that reproduces, still write `## Findings`, then the line `No in-goal scout still reproduces among <N> pending scouts.`, with `<N>` the exported count.
  - Reason: an empty file triggers a re-dispatch.

- The caller's shared verdict validation checks finding bodies. When standalone, request validation of <RUN_DIR>/scout-leg_<ts>.md from [validate-review-verdict](../../validate-review-verdict/SKILL.md) and report any failures.

### `<RUN_DIR>/scout-classification.md`

One line per exported scout id, none omitted: `#<id> - in-goal|off-goal - <one-line reason>`. An already-fixed scout reads `#<id> - in-goal, already fixed - <path:line at the reviewed revision that shows the fix>`, and gets no finding.

Main reads it for the final report and keeps it as the audit trail. It is never merged and never copied into a findings report.

## Return

The two paths written, the exported count, and the in-goal and off-goal counts.
