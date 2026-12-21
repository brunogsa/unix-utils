# Validation receipts

Create a fresh session scratchpad directory for each standalone or marked run. Use it for standalone final validation, marked branch checks and clean refactor baselines.

If quality-gate supplies its run directory, pass it to refactor workers. Quality-gate then handles final validation.

## Run a check

Resolve `proof_review_dir` to the installed [proof-review](../../proof-review/SKILL.md) skill directory.

When tracked files are clean, pass the existing check and current full HEAD SHA as follows.

```sh
python3 "$proof_review_dir/scripts/run-check-once.py" \
  --run-dir "$run_dir" --cwd "$checkout" --commit "$head" \
  --scope "$scope" --environment "$environment" -- <exact argv>
```

Pass the exact arguments (argv). For a compound shell command, pass the original shell, its command-string flag and the unchanged string.

Set the scope to whatever the check covers, such as the whole checkout or the sorted repo-relative paths it affects.

Use the same nonsecret environment key for equivalent fixture and service setups. Include check inputs outside Git.

A different checkout, HEAD, argv, scope or environment requires a separate receipt.
Use the same identity for merge and apply checks only when those inputs match.

Read the receipt and log. With no recorded problem, exit code zero means the check passed. Any nonzero check exit code means it failed, even 125.

A missing or rejected receipt or a recorded problem means the check was unavailable. Either a failed or unavailable check stops a marked branch's subtree.

Save output from direct runs to the scratchpad too.

If a check intentionally covers tracked edits, such as never-stage files or a refactor's precommit changes, run it directly. Save the exit status and log as working-tree evidence.

Write no receipt for that run. Unexpected local changes or a different HEAD prevent the check from verifying the intended commit.

## Refactor dispatch and report

Give each refactor worker this procedure, the run directory and the exact check inputs the caller knows. The worker identifies its checkout and HEAD immediately before the baseline.

Use the executor only for a clean baseline with known command, scope and environment. Run the precommit check on the edited working tree.

Measure elapsed time from assigning the first batch of fixes to receiving the last result. Use worker evidence to report TDD dispatches, units, RED, GREEN and repair checks.

Use the run log to count verification assignments and individually checked findings. Use executor results to count checker runs and receipt reuses. Count direct working-tree checks separately.

Include receipt and log paths. Report unavailable timing or counts as unmeasured.
