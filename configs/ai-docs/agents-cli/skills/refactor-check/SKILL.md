---
name: refactor-check
description: "Review changed code for behavior-preserving simplifications. Use on /refactor-check, 'refactor this', 'simplify what I just wrote', or a quality-gate dispatch."
---

# Refactor Check

Find behavior-preserving improvements to changed code and write a verdict. Apply selected findings through [address-verdicts](../address-verdicts/SKILL.md). The `refactor` agent applies fixes; dispatch the report-only `reviewer` for this skill.

## Usage

`/refactor-check [--base-ref <ref>] [--metrics] [<path-or-glob>]`

Standalone scope includes unpushed commits and staged, unstaged, and untracked files. An optional path or glob limits the scan. Use TDD's local cleanup for changes still in progress. Invoke this check during a task only when obvious widespread duplication or an inconsistent naming decision would otherwise spread.

When a review coordinator calls this skill, it supplies the [prepared inputs and output path](../review-common/references/leg-contract.md). The dispatched reviewer runs step 2 directly. Use the supplied diff, comparison scope, rules, and available measurements. The coordinator owns retry and output validation. Report split conventions to the coordinator for Scout routing.

## 1. Prepare a standalone review

Mint a scratch directory and run this command. Pass any path or glob as the optional path arguments.

```bash
work_dir=$(mktemp -d <scratchpad>/refactor.XXXXXX)
bash ~/.claude/skills/refactor-check/scripts/prep-refactor-context.sh [--base-ref <ref>] "$work_dir" [<path>...]
```

The prep script resolves an explicit base first, then the current branch's upstream, then the shared default-base resolver. It compares the merge base with the working tree. On an empty scope or preparation failure, report the reason and stop.

With `--metrics`, run `~/unix-utils/configs/ai-docs/agents-cli/scripts/measure-quality-metrics.py --diff <base>...HEAD --session-id <session-id>` once from the repo root, using the same base resolution. Save usable output from exit 0 or 1 to `$work_dir/quality-metrics.json`. Record the error there if measurement fails. Omit `--session-id` when no session ID exists. If the branch has uncommitted edits, say that the metrics cover committed changes only.

If the repository declares no layers, prepare the [inferred layer map](../metrics-review/references/layer-map.md) before dispatch. If no usable map or inference exists, report the gap and review observable structure.

Reserve a fresh CWD path named `verdict_refactor_<branch-slug>_<timestamp>.md`. Replace branch-name slashes with hyphens. Keep this prefix for `address-verdicts` discovery.

## 2. Review and write the verdict

For standalone use, dispatch one background `reviewer` with the output path, the rubric below, and the preparation artifacts. Point it to `diff`, `changed-files.txt`, `untracked-files.txt`, `commit-messages.txt`, and any available metrics or layer map. The reviewer reads the artifacts as prepared and uses targeted file reads to verify candidates.

Load the relevant code standards and apply the [structure rubric](references/structure-rubric.md). Keep the scan on the supplied scope. A duplication finding can name copies outside the diff if fixing only the changed copy would preserve the same maintenance problem.

Write to the exact output path in English using the [local review template](../review-common/references/local-review-template.md). Preserve the severity tag before the routing tag.

Add `[LINTER GAP]` after those tags for gaps a lint rule could catch. When the verdict is empty, put `No findings.` under `## Findings`.

Return the verdict path, count, one title per finding, and one `Scout:` line per split convention with counts and paths. The findings file carries the full details.

## 3. Present the standalone report

If the verdict is missing or empty, retry the reviewer once. If the retry fails, report that the findings are unavailable.

Run the shared [finding-body checker](../review-common/scripts/check-finding-bodies.py) on the artifact. Tighten flagged bodies and recheck at most twice.

Read the verdict end to end. Print its path, a one-line index per finding, and any remaining body violations. Record each split-convention Scout in the tasklist. End after the report.

## Flowchart (human-facing)

The [flowchart](assets/flowchart.md) is for human readers. Follow the numbered instructions above and regenerate the diagram when they change.
