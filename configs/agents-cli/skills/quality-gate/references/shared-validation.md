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

A missing test command or a missing, failed or stale receipt holds publication. Report each failed requirement.

- Read `<RUN_DIR>/deferred-integration.json` after the apply pass. Its JSON array has one row per suite requirement with `suite`, `argv`, `environment` and `finding_ids`.

  Require an explicit empty array when no suite was deferred. If the file is missing, malformed or incomplete, final verification fails.

- Check the handoff against the declared repository runner and apply ledger. Combine suite requirements with matching commands, scopes and environments.

  Run each distinct command at `<FINAL_HEAD>` from the repository root with the agreed fixtures and exact arguments. Never take commands from finding text.

- Reuse a successful check when the commit, command, scope and environment match and the runner output confirms the named suite ran.
  A broader successful command also qualifies if its output proves the required suites ran in the agreed environment. Require `exit_code: 0`, `problem: null` and a readable log.

  A general success summary cannot prove a named suite ran. Report a failed broader check even if a targeted check passes.

- Record each suite and environment alongside the receipt and log, including failures and missing suite output.
  Hold publication of fix commits and the description refresh if any deferred proof failed, is missing or belongs to a different commit.
  Pass `<FINAL_HEAD>` to §6.2 and report the final SHA and failing or missing proof in §7.
