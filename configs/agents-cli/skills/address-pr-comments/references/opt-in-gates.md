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

Run these checks only if the developer answered Yes to row 4. Ask only about the pre-push requirement. It includes a full-repo baseline even if the developer declined step 1c.

Before each dispatch, use [test standards](../../test-standards/SKILL.md) to check whether you can run the full suite locally. If you cannot, report that the requested check is unavailable and hold publication.

Use the same repo-wide lint and test commands for both runs as you would before opening a PR.

### Step 6. Record the baseline before the first edit

Start one `agent(subAgent=repo-green-runner, title=Repo-green baseline)` in the background with a fresh context. Pass `mode: baseline` and the repo-wide commands.

Ask how many times each checker ran. Wait for the baseline before editing.

In baseline mode, the runner records failures for comparison without fixing them.

Save the Log path, Failure signatures and Suite inventory in the run-state file's `repo_green.baseline`. Never copy the log content there.

### Step 7. Check provisional commits before drafting replies and judging the batch

Skip this check if the run created no commits. Record HEAD first so the main session can identify changes that invalidate thread evidence.

Start one `agent(subAgent=repo-green-runner, title=Repo-green gate)` in the background with a fresh context.

Pass `mode: gate`, the same repo-wide lint and test commands, and the baseline failures, log path and inventory.

Ask for the last SHA checked and the number of times each checker ran, including focused retries.

The runner reports the SHA for the tree it checked, even when it commits a repair after checking that tree.

`~/.claude/agents/repo-green-runner.md` defines how to classify failures and fix them in at most three cycles per signature. The runner reports pre-existing failures without fixing them.

Never manually fix a failure the runner returns.

Save the exact HEAD from the runner's verdict for the recheck and push.

Hold the push and replies if the checkout differs, the SHA is missing or the checks covered tracked changes absent from that commit.

For step 10, record how often the runner and step 1c ran each checker or reused earlier results.

Follow the runner's verdict.

- For `GREEN`, collect focused evidence for each changed target before drafting replies and judging the batch.

- For `GREEN-WITH-EXCEPTIONS`, hold publication if a required suite entry is missing. Otherwise perform the same recheck and include the Scout and Unclassifiable lists in step 10.

- For `HALT`, hold publication and report the failures the runner could not resolve.

If the baseline run halted or timed out, treat the missing comparison as `HALT` and stop before pushing.

After each code correction, rerun the same checks on the revised HEAD before [focused verification](verify-thread-fixes.md). Keep the general repair pass closed.

## Selected reviews in step 9b

Skip to step 9c if `selected_reviews` is empty. If the batch pushed no fixes, record that the selected reviews had no changes to check and continue to step 9c.

Call [review-fix-diff](../../../internal-skills/review-fix-diff/SKILL.md) once with the saved `selected_reviews` and the range from `<BATCH_BASE_SHA>` to the verified pushed HEAD. Omit `<SPEC_PLAN_PATHS>` because this workflow has no spec or plan.

Keep these reports outside mandatory judgment. Collect results only for the selected reviews. The `check-reviewer-writes.py` hook limits reviewers to reporting findings, so no new lint or test gate is needed.
