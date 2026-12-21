---
name: agents-md-review
description: "Review a branch diff for AGENTS.md or CLAUDE.md compliance and audit changes to those instructions. Use on instruction file review or from quality-gate."
---

# Repository instruction review

Check whether the branch follows the instructions in effect at the merge base. Review proposed changes to those instructions and write a verdict a reviewer can act on.

## Usage

`/agents-md-review [--auto] [--base-ref <ref>] [--out-dir <directory>]`

Quality-gate supplies prepared inputs and an explicit verdict path. For a standalone review, write `verdict_agents-md-review_<timestamp>.md` in the requested directory or the current directory.

`--auto` accepts setup defaults and only reports findings. If setup needs an input with no default, report the missing input and stop.

## 1. Accept or prepare the review context

Use the [shared leg contract](../prepare-review-context/SKILL.md) for the inputs each review needs.

For standalone reviews, follow [quality-gate base validation](../prepare-review-context/SKILL.md). Pin HEAD as the commit under review. Run [prepare-review-context](../prepare-review-context/SKILL.md) to compare it with the merge base.

Use the two fixed commit IDs, `diff.patch`, `changed-paths.txt` (including renames) and `base-rules.md` (the rules for each path).
Stop with a preparation error if any input is missing or belongs to a different comparison. The list of applicable rules may be empty.

## 2. Review compliance and instruction changes

Read the [review rubric](references/review-rubric.md). Check the entire diff against the base rules.

If an instruction file changes, load [agents-md-standards](../agents-md-standards/SKILL.md) and review the proposed instructions at the commit under review.

Use the prepared evidence and inspect sources in read-only mode. In PR mode, run no commands from the reviewed checkout. Verify the issue at the merge base before tagging it `[Pre-Existing]`.

## 3. Write the verdict

Use the caller's verdict path and the [finding grammar](../write-review-verdict/SKILL.md). If you found no issues, say so even if no base instructions applied.
Report any verification you couldn't perform as a gap. Leave reviewed files untouched. For standalone use, run [validate-review-verdict](../validate-review-verdict/SKILL.md) to check the verdict once.

The [flowchart](assets/flowchart.md) is for human readers. Do not load it during a review.
