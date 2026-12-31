# Shared validation

## Heavy commands

Run cheap checks first. Claim shared CPU for every authorized heavy command. In check-once, supply this argv after `--`.

- For unix-utils tests, `./configs/agents-cli/run-tests.py` claims capacity itself. Follow [check-once](../../proof-review/SKILL.md) for the snapshot and worker limits.

- Otherwise use `python3 ~/unix-utils/configs/agents-cli/scripts/run-with-capacity.py --cpu 1 --memory-mib 512 -- COMMAND...`. Size both estimates for peak demand including children.

For exclusive resources only, add `--slot NAME` before the wrapper's `--`. Use one name per resource across sessions and worktrees. Omit `--slot` for unix-utils. Hold and report refusals.

## Reviewed commit

The coordinator runs [shared checks](../../proof-review/SKILL.md). Before dispatch share inventory, receipts, CI evidence and gaps.

Review, repo-green and delivery share one run directory per pinned revision and input set. Keep one clean detached checkout and run directory per pinned base. Serialize identical requests through [proof-review](../../proof-review/SKILL.md).

Run check-once separately for final and base. Avoid automatic `--base-cwd`. Give each revision, command and attempt distinct, stable output paths including JUnit reports.

Share base receipts. Retain logs and reports. Keep the checkout until all consumers finish.

```sh
python3 <proof-review-dir>/scripts/run-check-once.py \
  --run-dir <RUN_DIR> --cwd <checkout-cwd> --commit <HEAD_SHA> \
  --scope <scope> --environment <environment> --snapshot "$snapshot" --pr PR-7 \
  -- ./configs/agents-cli/run-tests.py -- --junitxml="$report"
```

For [reuse](https://bazel.build/remote/caching), verify identical repository, checkout, commit, working directory, command, scope, environment key and inherited environment hash. Check tools, fixtures, dependencies, configuration and log integrity. Preserve failed receipts. Rerun affected checks in a fresh directory for changed or uncertain inputs.

Save reports outside the repo. Where authorized, wrap `pytest --collect-only -q -n 0` from `configs/agents-cli` with the capacity command. Keep complete stdout including every ID. Run `run-tests.py -- --junitxml=<absolute-report-path>`. Verify each outcome against the manifest.

## Repair checks

For repairs and corrections, [select checks](../../proof-review/SKILL.md) per original ID before handoff, rerun or reuse. Verify the returned plan and current proof against each authorized behavior and affected callers.

## Final commit

Verify each ID. Once otherwise ready, require one passing full run per PR or milestone at the integrated final SHA where mandated. Share identical receipts across gates.

Reconcile base and final inventories with execution reports. Hold unexplained losses, including prior passes, skips and missing targets.

After full-run failure, preserve evidence and finish focused repairs. Before rescheduling, the coordinator requires fresh independent verification of selected fixes and their effects. Retain attempts and review budgets. Each SHA needs fresh final proof.

For §6, pass `quality-gate-run-dir: <RUN_DIR>` in this session. The main agent handles the final `--test-cmd` and named integration proofs accepted from `/address-verdicts`.

Give workers exact commands and scopes for accepted lint and type checks.

Record the full final HEAD as `<FINAL_HEAD>`. Validate that SHA through [proof-review's runner](../../proof-review/SKILL.md) for the supplied test command and accepted lint or type checks.

Each accepted check needs a passing receipt with `exit_code: 0`, `problem: null` and a readable log. Reuse only on a full execution identity match.
If one command covers multiple accepted checks, use its receipt and output for each.

Report each failed requirement. Hold publication on any gap or failure pending the [publication decision](#draft-pr-exception).

- Read `<RUN_DIR>/deferred-integration.json` after the apply pass. Its JSON array has one row per suite requirement with `suite`, `argv`, `environment` and `finding_ids`.

  Require an explicit empty array if nothing was deferred. Missing, malformed or incomplete files fail final verification.

- Verify the handoff against the declared repo runner and apply ledger. Combine suite requirements with matching commands, scopes and environments.

  At `<FINAL_HEAD>`, run each distinct command from the repo root with agreed fixtures and exact arguments. Never take commands from finding text.

- Reuse a successful check when the commit, command, scope and environment match and the runner output confirms the named suite ran.
  A broader successful command also qualifies if its output proves the required suites ran in the agreed environment. Require `exit_code: 0`, `problem: null` and a readable log.

  General success summaries cannot prove a named suite ran. Report broader failures even when targeted checks pass.

- Record each suite, environment, receipt and log, including failures and missing suite output. Require final evidence for every deferred suite.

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

  For each failure outside measured baseline coverage, repeat the same focused check at the pinned base and final SHA. Compare complete logs under identical commands, scope, fixtures and environment. Use a full baseline only as a documented last resort when focused reproduction cannot establish equivalence.

  Require a written match for every failure by target, signature, count and failure lines. Hold any new, worsened or unclassifiable result.

- Require passing review, all required measurements and current approvals, including a fresh `harness-reviewer` PASS on the entire change where required.

  Verify every selected repair and affected behavior independently. Hold any other blocker, including failed focused proof or a failure that masks changed behavior.

- Preserve original nonzero receipts and measurements. Record the draft restriction, both SHAs, commands, exit codes, logs, reviewer comparison and each inherited failure in the verdict.

  Disclose each failure with evidence links in the draft and delivery report. Include the restriction with every result handoff.
