---
name: refactor-check
description: "Review changed code for behavior-preserving simplifications. Use on /refactor-check, 'find simplifications', or a quality-gate dispatch."
---

# Refactor Check

Find ways to simplify the changed code without changing its behavior. Dispatch `reviewer` to write the verdict. Use [address-verdicts](../address-verdicts/SKILL.md) to have the `refactor` agent apply selected fixes.

Use [reviewer standards](../reviewer-standards/SKILL.md) to classify simplifications before handing selected changes to the fixer.

## Usage

`/refactor-check [--base-ref <ref>] [--metrics] [<path-or-glob>]`

For an explicit request to apply a refactor, use the refactor agent with the requested scope.

Standalone reviews cover unpushed commits and staged, unstaged, and untracked files. An optional path or glob limits the scan.

Use TDD's local cleanup for changes still in progress. Run this check mid-task only to prevent obvious widespread duplication or inconsistent naming from spreading.

When a review coordinator calls this skill, it supplies the [prepared inputs and output path](../prepare-review-context/SKILL.md). Start at step 2 and use the supplied diff, comparison scope, rules, and available measurements.

The coordinator handles retries and validates the output. When different parts of the repository follow different conventions, tell the coordinator so it can route the Scout for follow-up.

## 1. Prepare a standalone review

Create a scratch directory and run this command. Pass any path or glob as the optional path arguments.

```bash
work_dir=$(mktemp -d <scratchpad>/refactor.XXXXXX)
python3 ~/.claude/skills/refactor-check/scripts/prep-refactor-context.py [--base-ref <ref>] "$work_dir" [<path>...]
```

The [preparation script](scripts/prep-refactor-context.py) tries the explicit base, the current branch's upstream, then the shared default-base resolver.

Its [tests](scripts/tests/) cover standalone preparation. It compares the merge base with the working tree. On an empty scope or preparation failure, report the reason and stop.

With `--metrics`, call [measure-code-changes](../../internal-skills/measure-code-changes/SKILL.md) with the resolved base, HEAD and session ID. Use its numeric report when available and record the reason for a missing measurement.

If the repository declares no layers, prepare the [inferred layer map](../../internal-skills/measure-code-changes/SKILL.md) before dispatch. If no usable map or inference exists, report the gap and review observable structure.

Reserve a new path in the current directory named `review_refactor_<branch-slug>_<timestamp>.md`. Replace slashes in the branch name with hyphens. Keep the prefix so `address-verdicts` can find the file.

## 2. Review and write the verdict

For a standalone review, dispatch one `reviewer` in the background with the output path, the rubric below, and the files from step 1.

Point it to `diff`, `changed-files.txt`, `untracked-files.txt`, `commit-messages.txt`, and any available metrics or layer map.

The reviewer uses those inputs as supplied and opens specific files to verify possible findings.

Load the relevant code standards. Stay within the supplied scope.

### Structure rubric

Propose changes within the reviewed scope that preserve behavior. Cite the exact lines and describe the simpler structure callers would use. Report behavioral defects through the appropriate review skill.

- **Layer boundaries.** Use the prepared layer map and label inferred layers. Flag I/O in business rules and state or responsibilities in the wrong layer.

- **Reuse.** Find existing helpers, types, or library facilities before recommending extraction. For nontrivial duplicates, name the shared behavior and list each path and line.

- **Structural clarity.** Flag unclear responsibilities, deep branching, dense expressions, misleading names, and interchangeable positional arguments. Name the path that becomes easier to follow.

- **Dead and speculative code.** Check reachability and callers. Flag dead branches, unused declarations, empty wrappers, and abstractions with no second use or current boundary.

- **Split conventions.** Compare the two naming or layout conventions. Limit your suggestion to changed code. Return a Scout with counts and paths showing where the other convention appears.

- **Measured thresholds.** When a metric supports a structural suggestion, cite its value and label from the supplied measurements. Threshold violations and runtime cost findings belong to `metrics-review`.

- **Suppressed checks.** Route the finding according to the defect the suppression hides.

### Verdict

A duplication finding can name copies outside the diff if fixing only the changed copy would leave the same maintenance problem.

Write to the exact output path in English using the [report format](../../formats/review-report.md). Choose severity with the [review writer’s rubric](../../internal-skills/write-review-report/SKILL.md). Put severity before the routing tag.

Add `[LINTER GAP]` after those tags for gaps a lint rule could catch. When the verdict is empty, put `No findings.` under `## Findings`.

Return the verdict path, count, one title per finding, and one `Scout:` line per split convention with counts and paths. The findings file carries the full details.

## 3. Present the standalone report

If the verdict is missing or empty, retry the reviewer once. If the retry fails, report that the findings are unavailable.

Run [validate-review-report](../../internal-skills/validate-review-report/SKILL.md) on the report file. Revise any finding text it flags and recheck at most twice.

Read the entire verdict. Print its path, one line per finding, and any remaining violations in the finding text. Record each Scout about competing conventions in the tasklist. Stop after the report.

## Flowchart (human-facing)

The [flowchart](assets/flowchart.md) is for human readers. Follow the numbered instructions above and regenerate the diagram when they change.
