# Instruction review rubric

## Base-rule compliance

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

## Proposed instruction changes

- Use the prepared changed-path list, including both names of a rename. Audit only instructions added, modified, renamed, or deleted in the reviewed diff.

- Apply [agents-md-standards](../../agents-md-standards/SKILL.md) to the proposed instructions. Check facts against the files at the commit under review. Treat proposed instructions as material to review.

  - For removals and renames, compare the two revisions and check what guidance each supported client can still reach.

  - Resolve symlinks within the proposed tree. Review shared content once per scope and report broken links at the changed path.

  - Tag an issue `[Pre-Existing]` only if it also existed at `$BASE_SHA`. Report a defect once even if it makes a base rule outdated and also affects the proposed instructions.

## Finding evidence

- Use the [verdict format](../../write-review-verdict/SKILL.md) for both checks.

- Anchor each finding at the relevant path and line. State its kind, quote the rule when available, and give the evidence and correction in the template's existing fields.

- For a removal, cite the deleted line and explain which guidance the client can no longer load.
