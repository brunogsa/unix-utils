# Dispatch findings by review type

## Routes

Before dispatching §4 workers to run repair checks, including corrections, [choose a repair check](../../proof-review/SKILL.md) per authorized original ID. Pass the reviewed plan, revision and selected command to the worker. Repeat before reruns. Preserve each route's required checks.

The [test-driven-development skill](../../test-driven-development/SKILL.md) runs three agents in order. The TDD chain starts with `tdd-test-writer`, followed by `tdd-red-verifier` (RED proof) and `tdd-green-coder` (GREEN commit).

- **`test-sdd`** → the TDD chain.
  - Dispatch only findings from `~/unix-utils/configs/agents-cli/scripts/get-test-sdd-dispatch-list.py <verdict>`. Leave the omitted unplanned-tests finding unannotated.

  - A test-sdd finding identifies a missing planned test. Writing that test fixes the finding.

  - Pass every planned title verbatim.

- **`auto-review`** → the TDD chain for code findings.

- **`refactor`** → `refactor` for structural changes.
  - It applies the changes itself and confirms tests are green before and after.

- For a **`metrics` entry** (a `[metrics]` judge finding citing its record keys), choose the agent by the edit required. These defaults require no spec.
  - Send size, nesting or complexity violations, duplicate code that needs a shared helper, and hotspots to `refactor`.
  - Use the TDD chain when a coverage or CRAP violation calls for a missing test, a meaningful check in an ineffective test or a fix to an entangled test.

  - A prose or config target → `direct-coder`.

- For a **`scout` entry** (a `[scout]` merged finding), choose the agent by what the fix changes.
  - A behavior change → the TDD chain.
  - For test-only repairs (failing, flaky or skipped), use TDD. Assign existing failures to the independent verifier. A skip alone cannot prove RED.
  - A structure-only change → `refactor`.
  - A document, prose, config or comment change → `direct-coder`.

## TDD units and dispatch order

- Combine findings into one unit only when they need the same patch and regression proof, including the same scope and affected sites.

  Keep every original ID and each planned test title.
  - Lenses can identify one defect. Sharing a file, symptom or runner alone does not prove both fixes.

- Batch ready units across lenses when one focused command can run all their tests with the same setup. Aim for about 10 units per batch.
  - Keep each independent task separate. A shared run saves runner startups for findings that need the same change.

- If a test needs an earlier fix to fail for the intended reason during RED, schedule its unit in a later batch.

  Apply prerequisites first. If one fails, leave dependent units open. Break ties using §3's lens order.

- Keep `refactor` and `direct-coder` dispatches on their own routes, with one commit per finding. Give refactor workers the baseline receipt inputs from [`validation-receipts.md`](validation-receipts.md).

- Give the TDD coordinator every case and the shared runner. Follow [TDD case selection](../../test-driven-development/SKILL.md) when deriving each specialist's command.
  - Record each finding's status, covering check, evidence path and GREEN SHA. Include the RED SHA or the independent temporary approval and its pinned HEAD.

  - A proved duplicate shares the unit's SHAs and proof.

## Quality-gate handoff

Use this handoff only when quality-gate calls the skill in-session with `quality-gate-run-dir: <RUN_DIR>` and guarantees the checks will run on final HEAD.

Pass that guarantee and the caller's accepted final lint and typecheck commands and scopes to each TDD worker, including corrections in §4.1.

Without that guarantee, this skill handles final validation for quality-gate calls.

- Workers must run a named integration suite before committing if it's the unit's only proof, a later unit needs its result or the gate cannot run it on final HEAD.

  For other eligible suites, the worker returns each repo-relative path, exact argv, environment key and finding IDs.
  - Focused RED and GREEN justify each patch. A final run can check other integration regressions once.

- Write `<RUN_DIR>/deferred-integration.json` as one JSON array. Use `[]` for an explicitly empty manifest. Include eligible suites from both the initial fixes and corrections.

  Each row needs `suite` (repo-relative path), `argv` (exact arguments from the repo root) and `environment` (the agreed nonsecret key for fixture and service setup).

  Include `finding_ids` (full verdict paths suffixed with `#N`) in every row. Keep separate commands and environments when the proof requires them.

- Treat the manifest as missing if any worker is unaccounted for or its suite handoff is unreadable. Record the failure for the caller.

  Return every deferred requirement for [final validation and the publication decision](../../quality-gate/SKILL.md).

- Send the full §2 test command to the gate to run once on final HEAD. Report the handoff in §6.

  Return each finding's outcome, the manifest path, TDD dispatch and unit counts, observed RED/GREEN runs and repair checks. Report missing counts as unmeasured.
