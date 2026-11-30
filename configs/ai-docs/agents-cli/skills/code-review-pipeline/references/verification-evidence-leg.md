# Verification-evidence leg

This leg runs the repo's checkers and the required runs of the changed path itself, and never takes the PR text's word for a result. It edits no source file: it writes only its findings file and its evidence section.

## Skills to load

- `evidence-standards` - the catalog and cross-cutting rules each agreed proof item is judged against in section 3.

The dispatch pushes in `<RUN_DIR>`, `<BASE_REF>`, the branch name and the risk tier. The tier sets the depth of the real run in section 3.

Write the findings to `<RUN_DIR>/verification-evidence_<ts>.md`, one file per run. Quality-gate's §4 confirms that file exists and is non-empty.

Write the evidence section to `<RUN_DIR>/evidence-section_<ts>.md`. This agent cannot write the CWD, so quality-gate main copies that section into the CWD `evidence_<branch-slug>.md`.

- The section holds the verbatim output of every checker run and every real run, at the reviewed commit and at the base commit.

- The section's heading names the reviewed commit sha the leg ran at.

## 1. Run each checker at the reviewed commit

- Run each checker the repo declares (lint, types, unit tests), scoped to the changed files where the checker allows it.

- A checker counts as declared when the repo's test runner collects it as a suite, such as a lint check written as a test file.
  - A command named in the runner's own text or the repo's docs counts too.
  - Why: a linter wired in as a collected suite never appears in the runner's text, so reading only that text skips it.

- A checker green at the reviewed commit is final: never run it at the base commit.

- A repo with no lint, type or unit checker, after checking the suites its test runner collects, gets one Recommended finding naming the gap, and nothing blocks.

- A checker that exists but cannot run gets one Important finding.

## 2. Re-run each red checker at the base commit

- A checker is red when the leg's own run fails, or when its CI badge on the PR is red.

- Compute the base commit once: `BASE_SHA=$(git merge-base HEAD <BASE_REF>)`, the commit the PR forked from; `<BASE_REF>` itself is the base branch's tip.

- Check out `$BASE_SHA` into a separate worktree under the scratchpad, never into the working tree, and run each red checker there.

- Write every checker's output file to `<RUN_DIR>`, never inside the worktree.

- When the leg's runs are done, delete the worktree directory the leg itself created (`rm -rf <that path>`, always under the scratchpad), then run `git worktree prune`.
  - Never use `git worktree remove --force` or a `git clean` that is not a dry run.

  - Why: checkers leave caches in the tree, so a plain `git worktree remove` refuses it, and the git guard blocks the forcing forms.

- Delete only a worktree this run created.

- Match failures by signature: the file plus the test name, or the lint rule plus the file. Never match by message text or line number.

- A failure that only the red CI badge shows, with the leg's own run green, takes its signature from that CI run's log.
  - When the log cannot be read or names no failure, the checker's CI failure is one plain Important finding.

- Count findings per checker per kind, never per failure.
  - One Important `[Pre-Existing]` finding naming `$BASE_SHA` covers the failures the base run also shows.

  - One plain Important finding covers the failures only the reviewed-commit run shows.

  - A checker with both kinds raises both findings.

- A checker missing or unable to run at the base commit leaves every failure plain Important, with no `[Pre-Existing]` tag.
  - Why: a failure is never called pre-existing without evidence from the base run.

## 3. Do the real run the tier requires

- Do the run the "Evidence the review requires" column of quality-gate's "Run count by tier" table names for the pushed-in tier, at the reviewed commit.

- A run is possible when an E2E harness and an environment exist. Write its verbatim output to the evidence section.

- Raise an Important finding that the required run could not be done when the tier requires a run and any of these holds, whatever the PR text claims.
  - The repo has no E2E harness for the changed path.

  - No environment exists to run it in.

  - The run errors before the change is exercised.

- A Low tier raises no such finding.

- Judge every item of the delivery's agreed proof list on every tier, Low included, against `evidence-standards`.
  - The tier sets only the depth of the real run above, never which items are judged.

- A `NOT PROVEN` line counts as one Important finding that fails its item.
  - It never blocks the delivery: the findings go in the report and the delivery proceeds.
  - Why: an item that cannot be proven is a fact the reader needs, not a reason to halt work.
