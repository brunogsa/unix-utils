# CLAUDE.md compliance leg

This leg judges a diff against the repo's written rules, and checks that those rules still match the code. It edits no source file: it writes only its findings file.

Write the findings to `<RUN_DIR>/claude-md-compliance_<ts>.md`, one file per run, even for the no-finding result below. Quality-gate's §4 confirms that file exists and is non-empty.

## 1. Read the rules at the base commit

- Compute the base commit once: `BASE_SHA=$(git merge-base HEAD <BASE_REF>)`. `<BASE_REF>` is the tip of the base branch, so the merge base is the commit the PR forked from.

- List the `CLAUDE.md` and `AGENTS.md` files from the base commit itself, with `git ls-tree -r --name-only $BASE_SHA`, never from the working tree.
  - Keep every one on the path of a changed file, from the repo root down to the file's directory, and read it with `git show $BASE_SHA:<path>`.

  - A file the PR adds has no base version and is not read.

  - A file the PR deletes is still read.

  - Why: the base commit's copy means a PR cannot relax a rule and then pass its own review.

- A repo with none on any changed path gets no finding. Report `claude-md-compliance leg: no CLAUDE.md or AGENTS.md on a changed path`.
  - That line is a result, not a failure.

## 2. Raise three kinds of finding

- **Broken rule**: the diff breaks a rule one of those files states. Quote the rule verbatim.
  - Anchor the finding on the diff line that breaks it.

  - Example: the file says "never call the payments API outside `billing/`" and the diff calls it from `orders/`.

- **Stale line**: the diff makes a rule's line untrue, such as renaming a script the line names. Raise a finding to fix that line in the same PR.
  - Raise none when the diff already edits that line.

- **Already wrong**: a line was untrue against the code before the diff. Raise a finding on it, tagged `[Pre-Existing]` and naming `$BASE_SHA`.
  - Example: the file says "config lives in `config/`" while the code reads `settings/`.

  - Raise it even when the diff touches neither the line nor the code it names.

## 3. Report

- Give each finding its rule's file path, the quoted line, and its kind.

- Never apply a fix for a `[Pre-Existing]` finding, whatever the run's auto-solve setting. Every other finding is judged and applied like the other legs' findings.
