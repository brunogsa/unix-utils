# Verification-evidence leg

This leg runs the repo's checkers and the required runs of the changed path itself, and never takes the PR text's word for a result. Report-only.

## 1. Run each checker at the reviewed commit

- Run each checker the repo declares (lint, types, unit tests), scoped to the changed files where the checker allows it.

- A checker green at the reviewed commit is final: never run it at the base commit.

## 2. Re-run each red checker at the base commit

- Check out `<BASE_REF>` into a separate worktree under the scratchpad, never into the working tree, and run the red checker there.

- A failure that also shows in the base run is one Important finding tagged `[Pre-Existing]`, naming the base sha.

- A failure only the reviewed-commit run shows is one plain Important finding.

- Never apply a fix for a `[Pre-Existing]` finding, whatever the run's auto-solve setting.

## 3. Do the required run of the changed path

- Where a run of the changed path is possible, run it at the reviewed commit.
  - It is possible when an E2E harness and an environment exist.

  - Write its verbatim output to `evidence_<branch-slug>.md` in the CWD.

- Raise an Important finding that the required run could not be done when any of these holds, whatever the PR text claims.
  - The repo has no E2E harness for the changed path.

  - No environment exists to run it in.

  - The run errors before the change is exercised.
