# Opt-in gates: green baseline, repo-green gate, and the review tails

All three gates are off unless step 0's pre-flight interview turned them on, and all three read their answer from the run-state file rather than re-asking.

Read this file at step 0, when phrasing those questions, and again at the step that consumes each answer.

## Green baseline check - step 1c

Runs only on a yes to step 0's "Green baseline check?" - otherwise skip straight to step 1d.

Discover the runners (cheap probe, no full project scan):

| Marker present | Lint candidate | Test candidate |
|---|---|---|
| `package.json` | `npm run lint` if `scripts.lint` defined | `npm test` if `scripts.test` defined |
| `Makefile` | `make lint` if `^lint:` target | `make test` if `^test:` target |
| `pyproject.toml` | `ruff check .` / `flake8` | `pytest` |
| `Cargo.toml` | `cargo clippy` | `cargo test` |

If multiple or no markers matched, use the persisted step-0 answer instead. Run lint then test:

```bash
(<lint-cmd> > <scratchpad>/apc-lint.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/apc-lint.txt; tail -20 <scratchpad>/apc-lint.txt; exit "$rc")
(<test-cmd> > <scratchpad>/apc-test.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/apc-test.txt; tail -30 <scratchpad>/apc-test.txt; exit "$rc")
```

If either is red, abort - fix pre-existing breakage first so cluster commits don't conflate new regressions with old.

## Repo-green gate - step 6 baseline and step 7 gate

Runs only on a yes to step 0 row 4 - a single toggle covering both the internal baseline dispatch below and the pre-push gate. The user is asked about the pre-push outcome only, never about the baseline capture separately.

This is a distinct mechanism from row 2 / 1c above, not a rerun of it. 1c runs the selected commands and aborts on pre-existing red before starting.

This gate is repo-wide, actively fixes any regression the batch itself introduced, then blocks the push until the repo is green. A "no" to row 2 has no bearing on whether row 4's internal baseline dispatch runs.

Check the global full-suite eligibility rule before either dispatch. If ineligible, report the requested gate unavailable and hold publication. Both eligible dispatches use the repo's **full**, repo-wide lint + test commands - the same ones you'd run before opening a PR, not just this batch's files.

**Baseline - dispatched at the start of step 6, before the first cluster edit.**

Dispatch one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green baseline)` in the background. Pass `mode: baseline` and the repo-wide lint and test commands. Request checker launch counts. Wait for the baseline before editing.

It fixes nothing in this mode - the run only gives the gate below evidence to diff against.

Record its **Log path** (never the log content), **Failure signatures**, and **Suite inventory** into the run-state file's `repo_green.baseline`.

**Gate - dispatched after provisional fixes and before drafting and batch judgment.**

Skip the gate when the run created no commits. Capture HEAD before dispatch so main can identify changes that invalidate thread evidence.

Dispatch one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green gate)` in the background. Pass `mode: gate`, the same repo-wide lint and test commands, and the baseline failures, log path and inventory. Request the last checked SHA and checker launch counts, including focused retries. The runner identifies the checked SHA from the checked tree, including a gate repair whose checked tree it then commits.

`~/.claude/agents/repo-green-runner.md` owns the gate's internals - classifying red, the per-failure fix loop and its own 3-cycle-per-signature budget, and the rule that pre-existing red stays reported, never fixed.

Never hand-fix a failure the runner handed back.

Require the runner's verdict to name the exact checked HEAD. Hold the push and
replies if the checkout differs, the SHA is missing, or the check used tracked
edits absent from that SHA. Persist the runner's SHA for the recheck and push.
Record checker launches and reuses from the runner and from step 1c for step 10.

What step 7 does with the verdict:

- `GREEN` - return to step 7 and collect focused evidence for any changed target before drafting and judging the batch.

- `GREEN-WITH-EXCEPTIONS` - hold publication if a required suite entry is missing. Otherwise perform the same recheck and carry the Scout and Unclassifiable lists into step 10.

- `HALT` - hold publication and report the runner's surviving red set.

If the baseline dispatch halted or timed out, the gate has nothing to diff against - treat that the same as `HALT` and stop before the push.

If the single batch judgment leads to a code correction, rerun the same
checks at final HEAD without a second review or general repair pass.

## Review tails - step 9b

Runs only on a yes to step 1d's persisted toggle. When it is off, skip straight to step 9c.

Otherwise dispatch the [shared review tails](../../review-fix-diff/SKILL.md).

Pass `<BASE_REF>` = `<BATCH_BASE_SHA>` and no `<SPEC_PLAN_PATHS>`, since this flow has no spec/plan.

The tails are report-only (the `check-reviewer-writes.py` PreToolUse hook enforces it), so they need no new lint/test gate.
