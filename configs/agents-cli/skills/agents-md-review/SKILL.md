---
name: agents-md-review
description: "Review a branch diff for AGENTS.md or CLAUDE.md compliance and audit changes to those instructions. Use on instruction file review or from quality-gate."
---

# Repository instruction review

Check a branch against its base instructions and review proposed instruction changes. Write a verdict for a reviewer to act on.

## Usage

`/agents-md-review [--auto] [--base-ref <ref>] [--out-dir <directory>]`

Quality-gate supplies prepared inputs and an explicit verdict path. For a standalone review, write `verdict_agents-md-review_<timestamp>.md` in the requested directory or the current directory.

`--auto` accepts setup defaults and keeps the review report-only. If setup needs an input with no default, report the missing input and stop.

## 1. Accept or prepare the review context

Use the [shared leg contract](../prepare-review-context/SKILL.md).

For a standalone review, follow the [quality-gate base validation](../prepare-review-context/SKILL.md). Pin HEAD as the reviewed commit and use the merge base as the comparison start. Run [prepare-review-context](../prepare-review-context/SKILL.md) to prepare the comparison.

Use the pinned reviewed commit and merge-base commit, `diff.patch`, the rename-aware `changed-paths.txt`, and the per-path `base-rules.md`.
Stop with a preparation error if any input is missing or belongs to a different comparison. The list of applicable rules may be empty.

## 2. Review compliance and instruction changes

Read the [review rubric](references/review-rubric.md). Check base-rule compliance across the reviewed diff. When an instruction file changes, load [agents-md-standards](../agents-md-standards/SKILL.md) and audit the proposed instruction at the reviewed revision.

Use the prepared evidence and inspect sources in read-only mode. In PR mode, run no commands from the reviewed checkout. Check baseline evidence before tagging any finding `[Pre-Existing]`.

## 3. Write the verdict

Use the caller's verdict path and the [finding grammar](../write-review-verdict/SKILL.md). If you found no issues, say so even if no base instructions applied.
Report any verification you couldn't perform as a gap. Leave reviewed files untouched. For standalone use, run [validate-review-verdict](../validate-review-verdict/SKILL.md) to check the verdict once.

Human-facing [flowchart](assets/flowchart.md). Do not load it for execution.
