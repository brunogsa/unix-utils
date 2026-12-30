# Optional checks and follow-up reviews

Read this file when preparing the step 0 questions and when using each answer. The baseline, full-repo check and each follow-up review default to off. Reuse the answers in the run-state file without asking again.

## Step 1c. Check for existing failures

Run this check only if the developer answered Yes to row 2. Identify lint and test commands by these markers without scanning the full project.

| Marker present | Lint candidate | Test candidate |
|---|---|---|
| `package.json` | `npm run lint` if `scripts.lint` exists | `npm test` if `scripts.test` exists |
| `Makefile` | `make lint` if `^lint:` matches | `make test` if `^test:` matches |
| `pyproject.toml` | `ruff check .` / `flake8` | `pytest` |
| `Cargo.toml` | `cargo clippy` | `cargo test` |

If no marker matches or more than one matches, use the saved answer from step 0. Run lint first, then tests.

```bash
(<lint-cmd> > <scratchpad>/apc-lint.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/apc-lint.txt; tail -20 <scratchpad>/apc-lint.txt; exit "$rc")
(<test-cmd> > <scratchpad>/apc-test.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/apc-test.txt; tail -30 <scratchpad>/apc-test.txt; exit "$rc")
```

If either check fails, stop. Fix existing failures first so later checks can identify regressions the batch introduces.

## Steps 6 and 7. Require full-repo checks before pushing

Enable steps 6 and 7 only for Yes on row 4. Keep row 2 independent. Confirm [local test eligibility](../../test-standards/SKILL.md) before each dispatch. Hold publication if required evidence is unavailable.

Use [`/quality-gate shared-validation`](../../quality-gate/SKILL.md) and [check-once](../../proof-review/SKILL.md) throughout. Preserve each command's log, receipt, report, measured SHA, execution count and reuse decision. Keep paths and per-signature attempts in run state across restarts. Report counts separately from step 1c in step 10.

### Step 6. Record the baseline before the first edit

Reserve one clean detached checkout at `<BATCH_BASE_SHA>` and one external run directory for all consumers of that base. Pin dependencies, fixtures, environment and exact focused, discovery and full lint and test commands.

Dispatch a fresh background `repo-green-runner` in `mode: baseline` with those inputs. Run cheap focused checks first and collect the complete test and lint inventory. Wait before editing. Stop on missing proof, incomplete discovery or timeout.

Save failure signatures, log path and inventory under `repo_green.baseline`. Preserve separate execution records for measured outcomes. Keep the base available through comparison.

### Step 7. Validate the independently reviewed batch

Skip full checks when the batch created no commits. Wait for focused proof and [independent verification](verify-thread-fixes.md) of committed behavior and exact draft replies. Pin the verified clean HEAD and draft fingerprint.

The main session runs each authorized full lint and test command once through check-once at that HEAD. Preserve complete results, including failures. Reuse matching evidence when only draft text changes.

Dispatch a fresh background `repo-green-runner` in `mode: gate`. Supply both pinned checkouts, both run directories, exact commands, baseline records, final receipts, logs, execution reports and cumulative attempts. Limit general repairs to three cycles per signature across handoffs. The runner alone repairs batch regressions.

On pending repairs, hold publication. Save commits and updated counts. Refresh focused checks, exact drafts, links and claims. Require fresh independent review of repairs, affected behavior and revised replies before another full run.

Return updated evidence and counts to a fresh runner. Preserve review limits.

Require `GREEN` at the exact reviewed HEAD. Verify receipts, execution coverage, checkout and drafts before final approval. Hold publication on exceptions, missing evidence, drift or halt. Report inherited failures and uncertain comparisons. Record the verified SHA and close general repairs.

After later code corrections, follow [independent reassessment](verify-thread-fixes.md) before full validation. Require `GREEN` for the corrected SHA under the same comparison rules. Keep general repairs closed. Hold failures and recheck HEAD before publication.

## Selected reviews in step 9b

Skip to step 9c if `selected_reviews` is empty. If the batch pushed no fixes, record that the selected reviews had no changes to check and continue to step 9c.

Call [review-fix-diff](../../../internal-skills/review-fix-diff/SKILL.md) once with the saved `selected_reviews` and the range from `<BATCH_BASE_SHA>` to the verified pushed HEAD. Omit `<SPEC_PLAN_PATHS>` because this workflow has no spec or plan.

Keep these reports outside mandatory judgment. Collect results only for the selected reviews. The `check-reviewer-writes.py` hook limits reviewers to reporting findings, so no new lint or test gate is needed.
