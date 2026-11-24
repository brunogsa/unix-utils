# CLAUDE.md compliance leg

This leg judges a diff against the repo's written rules, and checks that those rules still match the code. Report-only: it edits nothing.

## 1. Read the rules at the base commit

- List every `CLAUDE.md` and `AGENTS.md` on the path of each changed file, from the repo root down to the file's directory. Read each with `git show <BASE_REF>:<path>`.
  - Why: the base commit's copy means a PR cannot relax a rule and then pass its own review.

- Never read these files from the working tree.

- A repo with none on any changed path gets no finding. Report `claude-md-compliance leg: no CLAUDE.md or AGENTS.md on a changed path`.
  - That line is a result, not a failure.

## 2. Raise three kinds of finding

- **Broken rule**: the diff breaks a rule one of those files states. Quote the rule verbatim.
  - Anchor the finding on the diff line that breaks it.

  - Example: the file says "never call the payments API outside `billing/`" and the diff calls it from `orders/`.

- **Stale line**: the diff makes a rule's line untrue, such as renaming a script the line names. Raise a finding to fix that line in the same PR.
  - Raise none when the diff already edits that line.

- **Already wrong**: a line was untrue against the code before the diff. Raise a finding on it, tagged `[Pre-Existing]`.
  - Example: the file says "config lives in `config/`" while the code reads `settings/`.

  - Raise it even when the diff touches neither the line nor the code it names.

## 3. Report

- Give each finding its rule's file path, the quoted line, and its kind.

- Never apply a fix for a `[Pre-Existing]` finding, whatever the run's auto-solve setting.
