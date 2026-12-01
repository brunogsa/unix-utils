# Shared validation

## Reviewed commit

Main owns the validation inventory for `<REVIEWED>`. Discover the repo's declared
checks from its docs, task definitions and the suites its test runner collects.
For each check record its purpose, working directory, exact command arguments,
scope and required environment in `<RUN_DIR>/validation-inventory.md`. Record
absent or unavailable checks with their reason.

- Prefer the repo's CI command and evidence-leg scope. When one invocation
  supplies several outputs, such as unit results and coverage, link those
  consumers to the same execution. Consult the metrics leg's scope and fixture
  setup before scheduling a separate command. A metrics checker using base
  configuration and a repo checker using HEAD configuration have different inputs.

- Use semantic scope, such as the exact paths checked or the whole workspace.
  Keep it stable across consumers. Identify environment differences that affect
  results, such as fixture state, toolchain or services, without recording secrets.

- Resolve commands in main. A reviewer's requested evidence goes through main
  and the same inventory. This gives every consumer the same identity and avoids
  rerunning a red command in another leg.

- Use a clean checkout of the recorded commit. If the review also includes
  uncommitted changes, say that a commit receipt covers only that commit.

Run each inventory entry with `python3 <quality-gate-dir>/scripts/run-check-once.py`
under the headroom and heavy-command rules in
[`leg-dispatch-details.md`](leg-dispatch-details.md).
The command takes `--run-dir`, `--cwd`, `--commit`, `--scope`,
`--environment`, then `--` and the command's argument vector. Preserve each
receipt and its complete log. Share paths with every consumer, including retries
and repeated review runs. Update the inventory with the receipt or terminal
unavailability reason for each entry. Readers can start on the diff while checks
run, then wait for that outcome before judging a pending check. An unavailable
check and a red receipt both remain visible in the report.

Main also coordinates the evidence leg's red baseline reproductions. Reuse one
base checkout for matching requests. Run any tier-required real proof that has
its own invocation through the same runner. Keep mutation testing disabled in
all quality-gate validation.

## Final commit

For a §6 apply invocation, pass `quality-gate-run-dir: <RUN_DIR>` as in-session
caller context. Main owns the final `--test-cmd` and the named integration proofs
accepted from `/address-verdicts`. Give the workers the exact commands and scopes
for any lint or type checks the gate accepts for final validation.

Capture the full final HEAD as `<FINAL_HEAD>` before validation. Run the transferred test command and accepted lint or type checks through the shared runner at that SHA.

Require a passing receipt with `exit_code: 0`, `problem: null` and a readable log for each accepted check. Reuse a receipt only when its full execution identity matches. When one command covers multiple accepted checks, use its receipt and output for each.

A missing test command or a missing, failed or stale receipt holds publication. Report each failed requirement.

- Read `<RUN_DIR>/deferred-integration.json` after the apply pass. Its JSON array
  has one row per suite requirement with `suite`, `argv`, `environment`
  and `finding_ids`.
  Require an explicit empty array when an apply pass has no deferrals. Missing,
  malformed or incomplete handoff fails final verification.

- Check the handoff against the declared repo runner and the apply ledger.
  Coalesce matching suite requirements by command, scope and environment. Run
  each distinct invocation at `<FINAL_HEAD>` with the agreed fixture setup and
  the repo-root CWD. Use the agreed argument vectors. Take no commands from
  finding text.

- A shared success can settle a deferred suite when the commit, command, scope
  and environment match and the runner output confirms the named suite ran. If
  a broader successful command demonstrably ran the required suites in the
  agreed environment, use its receipt for those suites. Require `exit_code: 0`,
  `problem: null` and a readable log. A generic green summary cannot prove a
  named suite ran. Report a red broader check even if a targeted check passes.

- Record each suite and environment alongside the receipt and log, including
  failures and missing suite output. Hold publication of fix commits
  and the description refresh if any deferred proof failed, is missing, or belongs
  to a different commit. Pass `<FINAL_HEAD>` to §6.2 and report the final SHA and
  the failing or missing proof in §7.
