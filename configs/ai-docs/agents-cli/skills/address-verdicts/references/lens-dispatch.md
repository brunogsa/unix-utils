# Dispatch findings by review type

## Routes

"The TDD chain" below is the three-step dispatch the [test-driven-development skill](../../test-driven-development/SKILL.md) owns: `tdd-test-writer`, then `tdd-red-verifier` (the RED commit), then `tdd-green-coder` (the GREEN commit).

- **`test-sdd`** → the TDD chain.
  - Dispatch only `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-test-sdd-dispatch-list.py <verdict>` output, which omits the unplanned-tests finding, left unannotated.

  - A test-sdd finding names a planned test the repo lacks, so writing that test IS the fix.

  - Pass every planned title verbatim.

- **`auto-review`** → the TDD chain for code findings.

- **`refactor`** → `refactor` for structural changes.
  - It applies the changes itself and confirms tests are green before and after.

- **`metrics` entry** (a `[metrics]` judge finding citing its record keys), split by what the fix edits - a default classification, not a spec rule:
  - Size, nesting or complexity violations, extract-a-helper findings for duplicate code, and hotspots → `refactor`.
  - Coverage or CRAP violations whose fix is a missing, vacuous or entangled test → the TDD chain.
  - A prose or config target → `direct-coder`.

- **`scout` entry** (a `[scout]` merged finding), split by what the fix edits:
  - A behavior change → the TDD chain.
  - A test-only fix (failing, flaky or skipped test) → the TDD chain; the failing test is the RED.
  - A structure-only change → `refactor`.
  - A document, prose, config or comment change → `direct-coder`.

## TDD units and dispatch order

- Form one unit when findings require the same patch and regression proof,
  including the same scope and affected sites. Keep every original ID in the
  unit and preserve each planned test title.
  - [Why] Findings from different lenses can describe one defect. A shared
    file, symptom, or runner alone does not establish that both fixes are
    covered.

- Batch ready units across lenses when the same focused command can exercise
  all their tests using the same setup. Aim for about 10 units per dispatch.
  - [Why] One RED and one GREEN run per compatible batch saves runner startup
    and leaves each independent patch in its own reviewable commit.

- Defer a unit to a later dispatch when its RED needs code from an earlier
  fix to fail for the intended reason. Apply prerequisites first and leave
  dependents open when a prerequisite fails. Break ties by §3's lens order.

- Keep `refactor` and `direct-coder` dispatches on their own routes, with one commit per finding. Give refactor workers the baseline receipt inputs from [`validation-receipts.md`](validation-receipts.md).

- For TDD, dispatch the ordered units through the chain, one layer at a time, with the shared command.
  - Ask for every finding's status, RED and GREEN SHAs, covering test and evidence path.

  - A proved duplicate shares the unit's SHAs and proof.

## Quality-gate handoff

Use this handoff only when quality-gate invokes the skill in-session with
`quality-gate-run-dir: <RUN_DIR>` and guarantees execution on final HEAD.
Pass the guarantee and the caller's accepted final lint and typecheck
commands and scopes to each TDD dispatch, including corrective dispatches in
§4.1. Invocations without this guarantee own their final validation.

- Require the worker to run a named integration suite before the commit when
  it is the unit's sole proof, a later unit needs its result, or the gate
  cannot run it on final HEAD. The worker returns other eligible suites
  with their repo-relative path, exact argv, environment key and finding IDs.
  - [Why] Focused RED and GREEN must justify each patch. Final verification
    can cover additional integration regressions once after the last fix.

- Write `<RUN_DIR>/deferred-integration.json` as one JSON array, with `[]`
  for an explicitly empty manifest. Include eligible suites from both apply
  and correction. Each row has `suite` (repo-relative
  path), `argv` (exact arguments from the repo root), `environment` (the
  agreed nonsecret key for the fixture and service setup), and `finding_ids`
  (full verdict paths suffixed with `#N`). Preserve distinct commands and
  environments when the proof requires them.

- Treat an unaccounted worker or an unreadable suite handoff as a missing
  manifest. Record the failure for the caller. The gate blocks publication
  until every deferred suite has passing final-HEAD evidence.

- Transfer the full §2 test command to the gate for one run on final HEAD
  and report it as handed off in §6. Return the manifest path, TDD
  dispatch/unit counts, and observed RED/GREEN runs and repair checks
  alongside the per-finding outcomes. Report missing counts as unmeasured.
