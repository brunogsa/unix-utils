# Optional checks and follow-up reviews

The baseline, repo-green gate and each follow-up review default to off. Read the saved preflight answers from the run-state file. Never ask again.

Read this file when writing the step 0 questions and again at the step that uses each answer.

## Green baseline check - step 1c

Run this check only if the developer answered Yes to the baseline question in row 2.

Use the following markers to identify runners without scanning the full project.

| Marker present | Lint candidate | Test candidate |
|---|---|---|
| `package.json` | `npm run lint` if `scripts.lint` defined | `npm test` if `scripts.test` defined |
| `Makefile` | `make lint` if `^lint:` target | `make test` if `^test:` target |
| `pyproject.toml` | `ruff check .` / `flake8` | `pytest` |
| `Cargo.toml` | `cargo clippy` | `cargo test` |

If no marker matches or more than one matches, use the saved answer from step 0. Run lint first, then tests.

```bash
(<lint-cmd> > <scratchpad>/apc-lint.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/apc-lint.txt; tail -20 <scratchpad>/apc-lint.txt; exit "$rc")
(<test-cmd> > <scratchpad>/apc-test.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/apc-test.txt; tail -30 <scratchpad>/apc-test.txt; exit "$rc")
```

If either check fails, stop. Fix pre-existing failures first so the cluster commits clearly identify any new regressions.

## Repo-green gate - step 6 baseline and step 7 gate

Run both the internal baseline and the pre-push gate only if the user answered yes to row 4 in step 0.

Ask the user only about the pre-push outcome. Never ask separately about baseline capture.

Row 2 controls step 1c, which runs selected commands and stops before work begins if any fail.

Row 4 controls the repo-wide gate. It fixes regressions the batch introduced and blocks the push until the repo is green.

Even if the developer declines row 2, run the full-repo baseline when they choose row 4.

Before either dispatch, use [test standards](../../test-standards/SKILL.md) to check whether you can run the full suite locally.

If you cannot, report that the requested gate is unavailable and hold publication.

For both dispatches, use the **full** repo-wide lint and test commands you would run before opening a PR.

**Dispatch the baseline at the start of step 6, before the first cluster edit.**

Start one `agent(subAgent=repo-green-runner, title=Repo-green baseline)` in the background with a fresh context. Pass `mode: baseline` and the repo-wide lint and test commands.

Ask how many times each checker ran. Wait for the baseline before editing.

In baseline mode, the runner records failures for comparison without fixing them.

Save the **Log path**, **Failure signatures**, and **Suite inventory** in the run-state file's `repo_green.baseline`. Never copy the log content there.

**Dispatch the gate after provisional fixes and before drafting and judging the batch.**

Skip the gate when the run created no commits. Capture HEAD before dispatch so main can identify changes that invalidate thread evidence.

Dispatch one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green gate)` in the background.

Pass `mode: gate`, the same repo-wide lint and test commands, and the baseline failures, log path and inventory.

Ask for the last SHA checked and the number of times each checker ran, including focused retries.

The runner identifies the SHA from the tree it checked, including when it commits a repair after checking that tree.

`~/.claude/agents/repo-green-runner.md` defines how to classify failures and fix them within 3 cycles per signature. The runner reports pre-existing failures without fixing them.

Never manually fix a failure the runner returns.

Save the exact HEAD from the runner's verdict for the recheck and push.

Hold the push and replies if the checkout differs, the SHA is missing or the checks covered tracked changes absent from that commit.

For step 10, record how often the runner and step 1c ran each checker or reused earlier results.

Use the runner's verdict to decide whether to proceed in step 7.

- For `GREEN`, return to step 7 and collect focused evidence for any changed target before drafting and judging the batch.

- For `GREEN-WITH-EXCEPTIONS`, hold publication if a required suite entry is missing. Otherwise perform the same recheck and include the Scout and Unclassifiable lists in step 10.

- For `HALT`, hold publication and report the failures the runner could not resolve.

If the baseline dispatch halted or timed out, the gate has no basis for comparison. Treat this as `HALT` and stop before pushing.

If the single batch judgment leads to a code correction, rerun the same checks at final HEAD without a second review or general repair pass.

## Selected reviews in step 9b

Skip to step 9c if `selected_reviews` is empty. If the batch pushed no fixes, record that the selected reviews had no changes to check and continue to step 9c.

Call [review-fix-diff](../../review-fix-diff/SKILL.md) once with the saved `selected_reviews` and the range from `<BATCH_BASE_SHA>` to the verified pushed HEAD. Omit `<SPEC_PLAN_PATHS>` because this flow has no spec or plan.

Collect results only for the selected reviews. The `check-reviewer-writes.py` hook limits reviewers to reporting findings, so no new lint or test gate is needed.
