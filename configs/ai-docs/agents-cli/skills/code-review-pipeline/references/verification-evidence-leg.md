# Verification-evidence leg

This leg evaluates the shared checker results and the required runs of the changed path.
Receipts and real runs provide the evidence. It writes its findings and evidence section.

## Skills to load

- `evidence-standards` - the catalog and cross-cutting rules each agreed proof item is judged against in section 3.

The dispatch supplies `<RUN_DIR>`, `<REVIEWED>`, `<BASE_REF>`, the branch name, and
the risk tier. The tier sets the depth of the real run in section 3.

Write the findings to `<RUN_DIR>/verification-evidence_<ts>.md`, one file per run. Quality-gate's §4 confirms that file exists and is non-empty.

Write the evidence section to `<RUN_DIR>/evidence-section_<ts>.md`. This agent cannot write the CWD, so quality-gate main copies that section into the CWD `evidence_<branch-slug>.md`.

- The section holds the verbatim output of every checker run and every real run, at the reviewed commit and at the base commit.

- The section heading names `<REVIEWED>`.

## 1. Read the reviewed commit's checker receipts

- Read the check inventory and receipts from quality-gate. Match the reviewed
  commit, repository, command, scope and environment declared by the gate.
  Use the raw log and exit status. Read the same receipts on every evidence run.

  - [Why] Independent interpretations of one reviewer run preserve judgment without repeating
    the program that produced the evidence.

- A repo with no lint, type or unit checker, after checking the suites its test runner collects, gets one Recommended finding naming the gap, and nothing blocks.

- A declared checker with a missing, stale or unavailable receipt gets one Important finding.

## 2. Compare red checker results with the base commit

- A checker is red when its reviewed receipt has a completed nonzero exit
  or its PR CI badge is red.

- Use the gate's shared base checkout at `git merge-base <REVIEWED> <BASE_REF>`.
  The gate executor runs each red command once there using the shared checker runner,
  with equivalent scope and environment, and records the receipt in `<RUN_DIR>`.

- Compare these same base receipts across evidence runs. Green reviewed
  receipts require a base comparison only when CI reports a failure.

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

- Use the gate's shared execution for a real run the inventory already covers.
  Match its checkout, command, scope and environment. For a distinct proof,
  give the gate executor the reproduction command and fixture requirements.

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
