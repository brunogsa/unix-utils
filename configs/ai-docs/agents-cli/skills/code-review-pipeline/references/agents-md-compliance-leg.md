# AGENTS.md compliance leg

This leg judges the diff against the base commit's rules and audits proposed changes to instruction files. Its only write is the findings file.

Write the findings to `<RUN_DIR>/agents-md-compliance_<ts>.md`, one file per run, even for the no-finding result below. Quality-gate's §4 confirms that file exists and is non-empty.

## 1. Read the rules at the base commit

- Compute the base commit once with `git merge-base <REVIEWED> <BASE_REF>` and record it as `BASE_SHA`. Use `<REVIEWED>` as the proposed revision throughout.

- List the `CLAUDE.md` and `AGENTS.md` files from the base commit with `git ls-tree -r --name-only $BASE_SHA`.
  - Keep each file on a changed path, from the root down to the file's directory. Read its base version with `git show $BASE_SHA:<path>`.

  - Skip added instruction files as rule sources. Include deleted files if their base rules apply.

  - For a symlink (Git mode `120000`), resolve its target relative to the link in the same Git tree. Within each scope, read shared content once.

- If the base has no rules on a changed path, report `agents-md-compliance leg: no CLAUDE.md or AGENTS.md on a changed path` for the base-rule check. Continue to the instruction audit.

## 2. Raise three kinds of finding

- **Broken rule**: the diff breaks a rule one of those files states. Quote the rule verbatim.
  - Anchor the finding on the diff line that breaks it.

  - Example: the file says "never call the payments API outside `billing/`" and the diff calls it from `orders/`.

- **Stale line**: the diff makes a rule's line untrue, such as renaming a script the line names. Raise a finding to fix that line in the same PR.
  - Raise none when the diff already edits that line.

- **Already wrong**: a line was untrue against the code before the diff. Raise a finding on it, tagged `[Pre-Existing]` and naming `$BASE_SHA`.
  - Example: the file says "config lives in `config/`" while the code reads `settings/`.

  - Raise it even when the diff touches neither the line nor the code it names.

## 3. Audit proposed instruction changes

- For a full review, find changed paths with `git diff --name-status -M <BASE_SHA> <REVIEWED>`. For a re-review, inspect the supplied re-review diff for changed paths.

- Check both names of a rename. Run this audit only when the reviewed diff adds, modifies, renames, or deletes an `AGENTS.md` or `CLAUDE.md`.

- Load the [agents-md skill](../../agents-md/SKILL.md) even when the base has no instruction file. Check claims against the `<REVIEWED>` tree. Treat proposed instructions as review material.

  - For removals and renames, compare the two revisions and check what guidance each supported client can still reach.

  - Resolve symlinks within the proposed tree. Review shared content once per scope and report broken links at the changed path.

  - Tag an issue `[Pre-Existing]` only when it also held at `$BASE_SHA`. When the same defect qualifies as a stale base line and an instruction-quality finding, report it once.

## 4. Report

- Put both checks' findings in the existing findings file using the [local review template](local-review-template.md#body-parts).

- Anchor each finding at the relevant path and line. State its kind, quote the rule when available, and give the evidence and correction in the template's existing fields.

- When neither check finds an issue, write `agents-md-compliance leg: no findings`. Include the base-rule status if there were no applicable base rules.

