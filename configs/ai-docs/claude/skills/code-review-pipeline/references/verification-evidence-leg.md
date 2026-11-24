# Verification-evidence leg

This leg runs the repo's checkers and the required runs of the changed path itself, and never takes the PR text's word for a result. It edits no source file: it writes only its findings file and its evidence section.

The dispatch pushes in `<RUN_DIR>`, `<BASE_REF>`, the branch name and the risk tier. The tier sets the depth of the real run in section 3.

Write the findings to `<RUN_DIR>/verification-evidence_<ts>.md`, one file per run. Quality-gate's §4 confirms that file exists and is non-empty.

Write the evidence section to `<RUN_DIR>/evidence-section_<ts>.md`. This agent cannot write the CWD, so quality-gate main copies that section into the CWD `evidence_<branch-slug>.md`.

- The section holds the verbatim output of every checker run and every real run, at the reviewed commit and at the base commit.

- The section's heading names the reviewed commit sha the leg ran at.

## 1. Run each checker at the reviewed commit

- Run each checker the repo declares (lint, types, unit tests), scoped to the changed files where the checker allows it.

- A checker green at the reviewed commit is final: never run it at the base commit.

- A repo with no lint, type or unit checker gets one Recommended finding naming the gap, and nothing blocks.

- A checker that exists but cannot run gets one Important finding.

## 2. Re-run each red checker at the base commit

- A checker is red when the leg's own run fails, or when its CI badge on the PR is red.

- Compute the base commit once: `BASE_SHA=$(git merge-base HEAD <BASE_REF>)`. `<BASE_REF>` is the tip of the base branch, not the commit the PR forked from.

- Check out `$BASE_SHA` into a separate worktree under the scratchpad, never into the working tree, and run each red checker there.

- Match failures by signature: the file plus the test name, or the lint rule plus the file. Never match by message text or line number.

- A failure that only the red CI badge shows, with the leg's own run green, takes its signature from that CI run's log.
  - When the log cannot be read or names no failure, the checker's CI failure is one plain Important finding.

- Count findings per checker per kind, never per failure.
  - One Important `[Pre-Existing]` finding naming `$BASE_SHA` covers the failures the base run also shows.

  - One plain Important finding covers the failures only the reviewed-commit run shows.

  - A checker with both kinds raises both findings.

- A checker missing or unable to run at the base commit leaves every failure plain Important, with no `[Pre-Existing]` tag.
  - Why: a failure is never called pre-existing without evidence from the base run.

- Never apply a fix for a `[Pre-Existing]` finding, whatever the run's auto-solve setting.

## 3. Do the real run the tier requires

- Low: no real run. CI's badges count for the checkers CI runs, and every other checker's output is pasted verbatim.

- Medium: one real run of the changed path at the reviewed commit.

- High: a prod-like E2E run of every scenario at the reviewed commit, with external services mocked.

- A run is possible when an E2E harness and an environment exist. Write its verbatim output to the evidence section.

- Raise an Important finding that the required run could not be done when the tier requires a run and any of these holds, whatever the PR text claims.
  - The repo has no E2E harness for the changed path.

  - No environment exists to run it in.

  - The run errors before the change is exercised.

- A Low tier raises no such finding.
