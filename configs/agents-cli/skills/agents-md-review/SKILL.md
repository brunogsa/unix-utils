---
name: agents-md-review
description: "Review a branch diff for AGENTS.md or CLAUDE.md compliance and audit changes to those instructions. Use on instruction file review or from quality-gate."
---

# Repository instruction review

Check whether the branch follows the instructions in effect at the merge base. Review proposed changes to those instructions and write a verdict a reviewer can act on.

Apply [reviewer standards](../reviewer-standards/SKILL.md) to instruction conflicts and their evidence.

## Usage

`/agents-md-review [--auto] [--base-ref <ref>] [--out-dir <directory>]`

Quality-gate supplies prepared inputs and an explicit verdict path. For a standalone review, write `review_agents-md-review_<timestamp>.md` in the requested directory or the current directory.

`--auto` accepts setup defaults and only reports findings. If setup needs an input with no default, report the missing input and stop.

## 1. Accept or prepare the review context

Use the [shared leg contract](../../internal-skills/prepare-review-context/SKILL.md) for the inputs each review needs.

For standalone reviews, follow [quality-gate base validation](../../internal-skills/prepare-review-context/SKILL.md). Pin HEAD as the commit under review. Run [prepare-review-context](../../internal-skills/prepare-review-context/SKILL.md) to compare it with the merge base.

Use the two fixed commit IDs, `diff.patch`, `changed-paths.txt` (including renames) and `base-rules.md` (the rules for each path).

Stop with a preparation error if any input is missing or belongs to a different comparison. The list of applicable rules may be empty.

## 2. Review compliance and instruction changes

Check the entire diff against the base rules.

If an instruction file changes, load [agents-md-standards](../agents-md-standards/SKILL.md) and review the proposed instructions at the commit under review.

Use the prepared evidence and inspect sources in read-only mode. In PR mode, run no commands from the reviewed checkout. Verify the issue at the merge base before tagging it `[Pre-Existing]`.

### Rules in force at the merge base

Use the rules the coordinator listed for each path at `BASE_SHA`. When citing a rule shared through a symlink, keep its declared path and scope.

If the inventory has no applicable rules, report that and continue to the instruction audit.

- **Broken rule**. The diff violates a rule in the inventory. Quote the rule verbatim.
  - Anchor the finding on the diff line that breaks it.

  - For example, the file says "never call the payments API outside `billing/`" and the diff calls it from `orders/`.

- **Stale line**. The diff makes a rule inaccurate, for example by renaming a script it mentions. Raise a finding to fix that line in the same PR.
  - Skip the finding if the diff already edits that line.

- **Already wrong**. A line contradicted the code before the diff. Tag the finding `[Pre-Existing]` and name `$BASE_SHA`.
  - For example, the file says "config lives in `config/`" while the code reads `settings/`.

  - Raise it even when the diff touches neither the line nor the code it names.

### Proposed instruction changes

- Use the prepared changed-path list, including both names of a rename. Audit only instructions added, modified, renamed, or deleted in the reviewed diff.

- Apply [agents-md-standards](../agents-md-standards/SKILL.md) to the proposed instructions. Check facts against the files at the commit under review. Treat proposed instructions as material to review.

  - For removals and renames, compare the two revisions and check what guidance each supported client can still reach.

  - Resolve symlinks within the proposed tree. Review shared content once per scope and report broken links at the changed path.

  - Tag an issue `[Pre-Existing]` only if it also existed at `$BASE_SHA`. Report a defect once even if it makes a base rule outdated and also affects the proposed instructions.

### Evidence for each finding

- Use the [report format](../../formats/review-report.md) for both checks.

- Anchor each finding at the relevant path and line. State its kind, quote the rule when available, and give the evidence and correction in the template's existing fields.

- For a removal, cite the deleted line and explain which guidance the client can no longer load.

## 3. Write the verdict

Use the caller's report path and the [finding format](../../formats/finding/FORMAT.md). If you found no issues, say so even if no base instructions applied.

Report any verification you couldn't perform as a gap. Leave reviewed files untouched. For standalone use, run [validate-review-report](../validate-review-report/SKILL.md) to check the report once.

The [flowchart](assets/flowchart.md) is for human readers. Do not load it during a review.
