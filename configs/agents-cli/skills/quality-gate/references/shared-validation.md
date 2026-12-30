# Shared validation

## Reviewed commit

Complete [proof review preparation](../../proof-review/SKILL.md) before dispatching review legs. Give all consumers the final inventory and its receipts, CI evidence, or reasons for missing results. The coordinator runs shared checks.

For [focused checks and delivery](../../proof-review/SKILL.md), share the run directory and exact inputs across consumers. When a required full run already covers a named suite, verify its output before scheduling that suite separately.

## Repair checks

Before handing off repairs or corrections, require [repair check selection](../../proof-review/SKILL.md) per original ID before worker dispatch and any rerun or reuse. Check the returned plan and current proof against each authorized behavior and affected callers.

## Final commit

Run the required full command once on the integrated repairs at the final SHA. Keep focused verification per ID. A corrective commit needs fresh final proof. Grouping repairs never extends receipt validity.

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

  Have the reviewer compare complete logs and inventories for the pinned PR base and final SHA under identical commands, scope, fixtures and environment. Run missing baseline commands on the pinned base.

  Require a written match for every failure by target, signature, count and failure lines. Hold any new, worsened or unclassifiable result.

- Require passing review, all required measurements and current approvals, including a fresh `harness-reviewer` PASS on the entire change where required.

  Verify every selected repair and affected behavior independently. Hold any other blocker, including failed focused proof or a failure that masks changed behavior.

- Preserve original nonzero receipts and measurements. Record the draft restriction, both SHAs, commands, exit codes, logs, reviewer comparison and each inherited failure in the verdict.

  Disclose each failure and link evidence in the draft and delivery report. Keep the restriction with the result on every handoff.
