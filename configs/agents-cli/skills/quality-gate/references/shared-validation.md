# Shared validation

## Reviewed commit

Complete [proof review preparation](../../proof-review/SKILL.md) before dispatching review legs. Give all consumers the final inventory and its receipts, CI evidence, or reasons for missing results. The coordinator runs shared checks.

Run cheap checks first. Share one run directory per pinned revision and input set across review, repo-green and delivery. Keep one clean detached checkout and run directory per pinned base. Serialize identical requests through [proof-review](../../proof-review/SKILL.md).

Use separate check-once calls for final and base comparisons. Avoid automatic `--base-cwd`. Give each revision, command and fresh attempt distinct output paths, including JUnit reports. Reuse those paths within the attempt.

Retain prior logs and reports. Share base receipts and keep the detached checkout until all consumers finish.

```sh
python3 <proof-review-dir>/scripts/run-check-once.py \
  --run-dir <RUN_DIR> --cwd <checkout-cwd> --commit <HEAD_SHA> \
  --scope <scope> --environment <environment> -- <exact argv>
```

For [result reuse](https://bazel.build/remote/caching), verify identical repository, checkout, commit, working directory, command, scope, environment key and inherited environment hash. Check tools, fixtures, dependencies, configuration and the intact log. Preserve failed receipts for diagnosis. Refresh affected checks in a fresh directory on changed or uncertain inputs.

For unix-utils use `./configs/agents-cli/run-tests.py`. For other heavy commands put `python3 ~/unix-utils/configs/agents-cli/scripts/run-with-capacity.py --cpu 1 --memory-mib 512 -- COMMAND...` inside the runner's argv. Adjust estimates to peak demand.

Save discovery and execution reports outside the repository. Where authorized, wrap `pytest --collect-only -q -n 0` in the capacity command from `configs/agents-cli`. Retain complete stdout with every collected ID. For execution use `run-tests.py -- --junitxml=<absolute-report-path>`. Verify each outcome against the manifest.

## Repair checks

Before handing off repairs or corrections, require [repair check selection](../../proof-review/SKILL.md) per original ID before worker dispatch and any rerun or reuse. Check the returned plan and current proof against each authorized behavior and affected callers.

## Final commit

Keep focused verification per ID. Once otherwise ready, require one successful full run per PR or milestone at the integrated final SHA wherever policy requires it. Share identical final receipts across gates.

Reconcile base and final inventories with execution reports. Hold unexplained losses, including formerly passing tests, skips and missing targets.

After a full failure, preserve evidence and finish focused repairs. Require fresh independent verification of the selected fixes and their effects before the coordinator schedules another full run. Carry forward attempts and review budgets. Each new SHA needs fresh final proof.

For §6, pass `quality-gate-run-dir: <RUN_DIR>` as context in this session. The main agent handles the final `--test-cmd` and named integration proofs accepted from `/address-verdicts`.
Give workers the exact commands and scopes for any lint or type checks the gate accepts for final validation.

Record the full final HEAD as `<FINAL_HEAD>` before validation. Run the supplied test command and accepted lint or type checks through [proof-review's shared runner](../../proof-review/SKILL.md) at that SHA.

Require a passing receipt with `exit_code: 0`, `problem: null` and a readable log for each accepted check. Reuse a receipt only when its full execution identity matches.
If one command covers multiple accepted checks, use its receipt and output for each.

Report each failed requirement. Hold publication on any gap or failure pending the [publication decision](#draft-pr-exception).

- Read `<RUN_DIR>/deferred-integration.json` after the apply pass. Its JSON array has one row per suite requirement with `suite`, `argv`, `environment` and `finding_ids`.

  Require an explicit empty array when no suite was deferred. If the file is missing, malformed or incomplete, final verification fails.

- Check the handoff against the declared repository runner and apply ledger. Combine suite requirements with matching commands, scopes and environments.

  Run each distinct command at `<FINAL_HEAD>` from the repository root with the agreed fixtures and exact arguments. Never take commands from finding text.

- Reuse a successful check when the commit, command, scope and environment match and the runner output confirms the named suite ran.
  A broader successful command also qualifies if its output proves the required suites ran in the agreed environment. Require `exit_code: 0`, `problem: null` and a readable log.

  A general success summary cannot prove a named suite ran. Report a failed broader check even if a targeted check passes.

- Record each suite and environment alongside the receipt and log, including failures and missing suite output. Require final evidence for every deferred suite.

  Pass `<FINAL_HEAD>` to §6.2 and report the final SHA and failing or missing proof in §7.

## Draft PR exception

Only `/quality-gate` can lift a hold for completed nonzero final validation commands. Keep validation failed. Report `Publication gate: clear` for the specified draft operation only when all conditions below hold.

- Verify explicit authority for the exact repository, base, branch and final SHA before clearance. Allow only draft creation or an open draft update including reviewed fixes.

  For an otherwise eligible direct interactive update, [confirm both writes once](unreviewed-commits-and-refresh.md#confirm-publication) before clearance. Name the draft, target, SHA and failures. Reuse that decision. Hold on decline or silence.

  Keep read-only runs read-only. Automatic flags alone cannot authorize this exception. Skill callers supply their own scoped authority and handle their own writes.

  Recheck permission, target and draft status before each write and on resume. Hold on drift or uncertainty. Exclude ready-for-review, merge, auto-merge and unrelated publication.

- Run every required command to completion at `<FINAL_HEAD>`. Verify each receipt's full identity, `problem: null`, exit code and readable log, including for deferred suites.

  Hold on skips, timeouts, infrastructure errors, incomplete output, stale inputs or missing targets.

- Use the fresh independent repo-green runner when enabled. Keep the gate held until the caller returns its comparison. Otherwise dispatch a fresh read-only reviewer.

  For each failure outside measured baseline coverage, reproduce the same focused check at the pinned base and final SHA. Compare complete logs under identical commands, scope, fixtures and environment. Run a full baseline only as a documented last resort when focused reproduction cannot establish equivalence.

  Require a written match for every failure by target, signature, count and failure lines. Hold any new, worsened or unclassifiable result.

- Require passing review, all required measurements and current approvals, including a fresh `harness-reviewer` PASS on the entire change where required.

  Verify every selected repair and affected behavior independently. Hold any other blocker, including failed focused proof or a failure that masks changed behavior.

- Preserve original nonzero receipts and measurements. Record the draft restriction, both SHAs, commands, exit codes, logs, reviewer comparison and each inherited failure in the verdict.

  Disclose each failure and link evidence in the draft and delivery report. Keep the restriction with the result on every handoff.
