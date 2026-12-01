# Validation receipts

Allocate one fresh directory in the session scratchpad for each standalone or marked
invocation. Use it for standalone final validation, marked branch checks and clean
refactor baselines. When quality-gate calls the skill with its run directory, pass
that directory to refactor workers and leave final validation with quality-gate.

## Run a check

Resolve `proof_review_dir` to the installed [proof-review](../../proof-review/SKILL.md) skill directory.
For a clean tracked checkout, pass the existing check and current full HEAD SHA:

```sh
python3 "$proof_review_dir/scripts/run-check-once.py" \
  --run-dir "$run_dir" --cwd "$checkout" --commit "$head" \
  --scope "$scope" --environment "$environment" -- <exact argv>
```

Supply the exact argv. For an existing shell compound command, pass the original
shell, its command-string flag and the unchanged string as argv. Use the check's
coverage for scope, such as the whole checkout or the sorted repo-relative affected
paths. Use the same nonsecret environment key for equivalent fixture and service
setup, including check inputs outside Git. A different checkout, HEAD, argv,
scope or environment needs its own receipt.
Use the same identity for merge and apply checks only when those inputs match.

Read the returned receipt and log. A receipt with no problem and exit code zero
proves the check. A receipt with no problem and a nonzero check exit code reports
red, including a check that itself exits 125. A missing receipt, a rejected receipt,
or a recorded problem reports unavailable. A marked branch stops its subtree for
either result. Save direct-run output to the scratchpad as well.

When a check intentionally covers tracked working-tree edits, including never-stage
files or a refactor's precommit proof, run the command directly and save its
exit status and log as working-tree evidence. Do not write a receipt for that
execution. An unexpected dirty checkout or changed HEAD cannot prove the intended
committed state.

## Refactor dispatch and report

Pass each refactor worker this procedure, the run directory and exact check inputs
that the caller knows. The worker resolves its current checkout and HEAD just before
the baseline. Use the executor only for a clean baseline with known command, scope
and environment. Keep the precommit check on the edited working tree.

Record apply elapsed time from the first apply dispatch through the last returned
apply result. Report TDD dispatches, units, RED, GREEN and repair checks from the
worker evidence. Count verification dispatches and individually checked findings
from the run ledger. Report checker executions and receipt reuses from the executor
results and count direct working-tree checks separately. Include receipt and log
paths. Report unavailable timing or counts as unmeasured.
