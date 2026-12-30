# Validation receipts

Create a fresh session scratchpad directory for each standalone or marked run. Use it for standalone final validation, marked branch checks and clean refactor baselines.

If quality-gate supplies its run directory, pass it to refactor workers. Quality-gate then handles final validation.

## Run a check

When tracked files are clean at the intended commit, call [proof-review](../../proof-review/SKILL.md) with `check-once`.

Pass the run directory, checkout working directory, full HEAD SHA, exact command arguments, scope and nonsecret environment key. Use identical inputs for merge and apply checks only when they cover the same work under the same conditions.

Keep the returned status, exit code, receipt and log paths, reuse flag and any explanation. Unexpected tracked edits or a different HEAD make verification of the intended commit unavailable.

For intentional tracked edits, run the check directly after any required [repair preflight](#refactor-dispatch-and-report). Save its exit status and full log in the scratchpad as working-tree evidence. Write no receipt.

Stop a marked branch's subtree if validation fails or is unavailable.

## Refactor dispatch and report

Give each refactor worker this procedure, the run directory and the exact check inputs the caller knows. For repairs, include the original ID, reviewed plan, revision and approved command. The worker identifies its checkout and HEAD immediately before the baseline.

Use `check-once` only for a clean baseline with known command, scope and environment. For a repair baseline, include `--repair-plan PLAN --repair-id ID` before execution or reuse.

For repairs, the worker sends the edited working tree fingerprint to the coordinator. The coordinator reviews a fresh [repair plan](../../proof-review/SKILL.md) per original ID for that fingerprint. Repeat on changed inputs and retries.

Before running the same mandatory repair commands directly, the worker preflights each against the current fingerprint. If the plan is unavailable, the fingerprint changes or the selected command differs from the required command, hold that ID and report it pending to the coordinator before execution or commit.

Return the updated plan with current evidence per original ID.

Measure elapsed time from assigning the first batch of fixes to receiving the last result. Use worker evidence to report TDD dispatches, units, RED, GREEN and repair checks.

Use the run log to count verification assignments and individually checked findings. Use `check-once` results to count checker runs and receipt reuses. Count direct working-tree checks separately.

Include receipt and log paths. Report unavailable timing or counts as unmeasured.
