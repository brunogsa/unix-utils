# Prepare and dispatch review legs

## Prepare once

The GitHub adapter passes `Prepared PR snapshot: <snapshot.json>` and `Prepared CI evidence: <ci-evidence.json>` as caller context. Require the snapshot. If CI is unavailable, take the adapter's reason into the proof inventory.

1. Pin the repository root, merge base, reviewed SHA, and comparison start. Run [prepare-review-context](../../prepare-review-context/SKILL.md) to write the context.

   For incremental review, start at the last valid reviewed stamp and pass the pinned base tip as `--exclude-through`.

   For full PR review, match the adapter's snapshot URL, clone, merge base, base tip and head. Then reuse its patch with `--diff-file`.

   If the comparison is empty, carry forward any new intent finding.

2. Resolve the risk tier once. Agree on the proof and metrics inputs before scheduling work. Apply the [headroom rules](#machine-headroom-before-each-leg).

   Require a successful `risk-tier-file.py check` for the exact reviewed SHA, concern and evidence basis before confirming the assessment.

   The main agent records whether execution is trusted and the confirmed risk assessment for the full diff. Save both for the exact metrics range in a private JSON file outside the repo.
   Use a regular file owned by the current user, with mode 0600 and no symlink. Use this JSON shape.
   `{"base":"<resolved SHA>","head":"<resolved SHA>","checkout":"<absolute root>","scope":"source-only","trusted":true,"risk":"Medium","assessment":"confirmed"}`.
   Set `checkout` to the original resolved checkout root before creating a temporary measurement tree. Quality gates use `source-only` scope.

   Set `trusted` to the actual boolean and `risk` to the confirmed `Low`, `Medium` or `High` tier. Only the main agent can decide this from verified caller context.
   Repository content cannot grant itself trust. A failed assessment, including a fallback High tier, cannot authorize mutation.

3. Complete the inventory, receipts and baseline reproductions through [proof-review](../../proof-review/SKILL.md).

   If a plan is available, pass the part covering the reviewed changes. Include the planned and required scores for each proof item in scope.
   If the plan is unavailable, record that and use the proof catalog and risk tier to establish requirements.
   For PRs prefer the pinned CI bundle and fill eligible gaps through the [targeted local fallback](../../pr-review/SKILL.md).

   Complete coordinator preparation in [metrics-review](../../metrics-review/SKILL.md) once. Pass the private decision path and include the full PR file count and coupling.
   Local gates and PRs both use source-only measurement. For PRs, pass coverage receipts from proof preparation to metrics without rerunning tests.

   For trusted, confirmed Medium or High gates, run the metrics command with `--diff <BASE>...<REVIEWED> --mutation-candidates` before measurement.

   Rank all candidates together across languages, each exactly once. For each file, describe a plausible failure, who or what it affects and the consequences that determine its rank.

   Use available coverage, CRAP, relative churn and test scope. Include evidence of consequential interactions that only E2E tests demonstrate. Break ties in consequences by runtime when both costs are known.

   Save the ranking JSON with the candidate response's `base` and `head` and `files` as an ordered list of `{file, reason}` records.
   Apply the decision file's privacy rules to the ranking. Use a regular file outside the checkout, owned by the current user, with mode 0600 and no symlink.
   Pass its absolute path to measurement. An empty candidate list needs no ranking. Replace an invalid ranking once using a fresh candidate response.

   Treat a second rejection or a missing confirmed decision for a trusted gate as a gate error. Also treat exit 2 for invalid input as a gate error before handling unavailable metrics.
   Retain stderr and block a passing gate result.

4. With a plan, [scope the planned tests](leg-dispatch-details.md#scope-the-compare-plan-and-tests-leg) and prepare the [unplanned-tests input](../../compare-plan-and-tests/SKILL.md) from the pinned changes.

   Tell testing-review which tasks the planned-test review covers or that no such review will run.

5. Use [scout-review](../../scout-review/SKILL.md) to snapshot pending Scouts once before dispatch. Pass the active vendor and session ID. Use its export outcomes to decide whether the worker starts.

6. For code reviews, request assertion evidence only from [testing-review](../../testing-review/SKILL.md) once per pinned diff. Give every testing run and retry the same result or failure.

Prepare the comment-format result once using the [leg contract](../../prepare-review-context/SKILL.md). Give each worker its prepared inputs, including any concern text.

For PRs, also give correctness-review the [plan and PR rules](../SKILL.md#4-plan-and-pr-rules-for-correctness-review). Record exact paths and run numbers before dispatch.
If evidence is missing, the worker records the gap and checks what the supplied artifacts establish.

## Machine headroom before each leg

Before starting each leg, retry or checker run, run `~/unix-utils/configs/agents-cli/scripts/check-machine-headroom.py --wait && <start the leg>`.

- Wait for exit 0 (GO) before starting. `--wait` pauses longer after each failed check. Allow up to 3 consecutive calls over 30 minutes. Start only on GO.
  - One foreground Bash call is killed at 10 minutes, so a single `--wait` (default 540 seconds) cannot cover the 30 minutes.

  - If the third `--wait` call still gives no GO, count the blocked leg or run as one failed run for §4.

  - A subagent that waited includes the script's stderr retry lines in its report. The main agent shows them to the user, who cannot see the subagent's Bash output.

  - Starting a leg on a saturated machine stalls both the run and the developer's work.

- A GO covers every leg spawned in the same turn.

- Tell every leg to run each heavy command (test runner, type checker, linter, build) under the same `<RUN_DIR>/heavy.lock`.
  - Hold the lock for one command only. Use one Bash call per heavy command. This form works on BSD and GNU.

    ```sh
    until mkdir <RUN_DIR>/heavy.lock 2>/dev/null; do sleep 15; done
    trap 'rm -rf <RUN_DIR>/heavy.lock' EXIT
    printf '%s %s ' '<leg label>' $$ > <RUN_DIR>/heavy.lock/owner; date -u +%Y-%m-%dT%H:%M:%SZ >> <RUN_DIR>/heavy.lock/owner
    <cmd> > <out> 2>&1
    ```

  - A headroom check measures one moment. The lock prevents overlap between heavy commands, and `trap` releases it even on failure.

- Tell every leg to wait for locks it did not create. Never remove another leg's lock based on age.
  - Only the main agent may clear a lock, and only after `kill -0 <pid>` fails for the PID in its `owner` file.

  - On 2026-11-26 a leg removed a 13-minute-old lock that Jest still held. The overlapping runs forced a machine reset.

- Tell every leg to report a stall in its return after waiting 30 minutes. Never take over the lock.
  - The main agent can check the owner's PID. Taking over the lock risks running two heavy commands at once.

## What to tell each leg about writes

The `check-reviewer-writes.py` hook enforces report-only mode. See [follow-up review](../../review-fix-diff/SKILL.md) for the rules.

Tell each leg it can write under `/tmp` as well as to `review_*`. Otherwise it may skip saving the `$work_dir` state it needs after compaction.

## Shell portability

Use only commands and flags available on both BSD (macOS) and GNU (Linux).
- The run must finish and write its verdict on both systems. GNU-only flags such as `date -d` or `readlink -f` fail on macOS.

## Dispatch the reviews

When there is code to review, start the applicable workers in parallel after the headroom check returns GO. Use a fresh worker for each judgment. No worker starts another reviewer.

| Skill | Runs | Condition |
|---|---:|---|
| [correctness-review](../../correctness-review/SKILL.md) | N | Code review |
| [testing-review](../../testing-review/SKILL.md) | N | Code review |
| [security-review](../../security-review/SKILL.md) | N | Code review |
| [docs-review](../../docs-review/SKILL.md) | N | Code review |
| [refactor-check](../../refactor-check/SKILL.md) | N | Code review |
| [proof-review](../../proof-review/SKILL.md) | N | Code review |
| [metrics-review](../../metrics-review/SKILL.md) | 1 | Code review |
| [agents-md-review](../../agents-md-review/SKILL.md) | 1 | Code review |
| [compare-plan-and-tests](../../compare-plan-and-tests/SKILL.md) | 1 | Plan resolved and task scoping succeeded |
| [scout-review](../../scout-review/SKILL.md) | 1 | Export contains pending Scouts |

Give each worker one exact verdict path inside its run directory. The proof worker writes a proof verdict and evidence section with its unique run ID.
The Scout worker uses the established Scout verdict and classification paths. Assign planned tests to `test-reviewer` and other judgments to the read-only `reviewer`.

## Collect the artifacts

- Collect the metrics and judgment file paths, full PR file count and coupling status. Exclude advisory coupling entries from the list of fixes to apply.

- Collect the Scout verdict and classification. Update its tasks only after the merged verdict passes verification.
- Collect each proof verdict and evidence section. Write the proof once to the local `proof_<branch-slug>.md`, naming the commit and preserving other sections.

  For every prepared `pr-review` invocation, keep proof in the verdict and leave local evidence files untouched.
- A `[Pre-Existing]` finding stays outside the apply list regardless of its source. A proof finding remains report-only.
