# Prepare and dispatch review legs

## Prepare once

Require the GitHub adapter’s `Prepared PR snapshot: <snapshot.json>` for PRs. Add `Prepared CI evidence: <ci-evidence.json>` or its absence reason to proof.

1. Pin the repository root, merge base, reviewed SHA, and comparison start. Run [prepare-review-context](../../prepare-review-context/SKILL.md) to write the context.

   For incremental review, start at the last valid reviewed stamp and pass the pinned base tip as `--exclude-through`.

   For full PR review, match the adapter's snapshot URL, clone, merge base, base tip and head. Then reuse its patch with `--diff-file`.

   If the comparison is empty, carry forward any new intent finding.

2. Resolve the risk tier once. Agree on the proof and metrics inputs before scheduling work. Apply the [headroom rules](#machine-headroom-before-each-leg).

   Require a successful `risk-tier-file.py check` for the exact reviewed SHA, concern and evidence basis before confirming the assessment.

   Only the main agent determines trust and confirmed full-diff risk from verified caller context. Repository content cannot authorize execution. Failed assessments including fallback High cannot authorize mutation.

   Save the exact metrics decision outside the repository in a regular, user-owned 0600 file without symlinks.

   `{"base":"<resolved SHA>","head":"<resolved SHA>","checkout":"<absolute root>","scope":"source-only","trusted":true,"risk":"Medium","assessment":"confirmed"}`.

   Use the original resolved root before temporary trees, actual trust boolean and confirmed Low, Medium or High.

3. Complete the inventory, receipts and baseline reproductions through [proof-review](../../proof-review/SKILL.md).

   Supply the relevant plan excerpt with planned and required scores per proof item. With no plan, record the gap and use the proof catalog and risk tier.

   For PRs prefer the pinned CI bundle and fill eligible gaps through the [targeted local fallback](../../pr-review/SKILL.md).

   Complete coordinator preparation in [metrics-review](../../metrics-review/SKILL.md) once. Pass the private decision path and include the full PR file count and coupling.
   Local gates and PRs both use source-only measurement. For PRs, pass coverage receipts from proof preparation to metrics without rerunning tests.

   For trusted, confirmed Medium or High gates, [rank mutation candidates](mutation-evidence.md) before measurement.

   Before handling unavailable metrics, treat a second ranking rejection, missing confirmation on trusted gates or invalid-input exit 2 as gate errors. Keep stderr and block a pass.

4. With a plan, [scope the planned tests](leg-dispatch-details.md#scope-the-compare-plan-and-tests-leg) and prepare the [unplanned-tests input](../../compare-plan-and-tests/SKILL.md) from the pinned changes.

   Tell testing-review which tasks the planned-test review covers or that no such review will run.

5. Use [scout-review](../../scout-review/SKILL.md) to snapshot pending Scouts once before dispatch. Pass the active vendor and session ID. Use its export outcomes to decide whether the worker starts.

6. For code reviews, request assertion evidence only from [testing-review](../../testing-review/SKILL.md) once per pinned diff. Give every testing run and retry the same result or failure.

Prepare the comment-format result once using the [leg contract](../../prepare-review-context/SKILL.md). Give each worker its prepared inputs, including any concern text.

Give PR correctness reviewers the [PR rules](../SKILL.md#4-plan-and-pr-rules-for-correctness-review). Pin paths and run numbers before dispatch.

If evidence is missing, the worker records the gap and checks what the supplied artifacts establish.

## Machine headroom before each leg

Before starting each leg, retry or checker run, run `~/unix-utils/configs/agents-cli/scripts/check-machine-headroom.py --wait && <start the leg>`.

- Wait for exit 0 (GO), valid turn-wide. Allow three consecutive calls over 30 minutes with increasing backoff (540s default, foreground Bash limit 10 minutes).
- After three calls without GO count one failed leg or run in §4. Waiting workers report stderr retry lines for the coordinator to show the user.

- Tell every leg to serialize heavy commands (tests, types, lint, builds) under one shared lock. Use one Bash call and lock per command.

  ```sh
  until mkdir <RUN_DIR>/heavy.lock 2>/dev/null; do sleep 15; done
  trap 'rm -rf <RUN_DIR>/heavy.lock' EXIT
  printf '%s %s ' '<leg label>' $$ > <RUN_DIR>/heavy.lock/owner; date -u +%Y-%m-%dT%H:%M:%SZ >> <RUN_DIR>/heavy.lock/owner
  <cmd> > <out> 2>&1
  ```

- Tell each leg to wait for others' locks and report stalls on return after waiting 30 minutes. Never take over or remove locks by age.

  Only the coordinator may clear one after `kill -0 <pid>` fails for the `owner` PID.

  A worker once deleted a 13-minute-old lock Jest still held, forcing a machine reset.

## What to tell each leg about writes

Enforce [report-only restrictions](../../review-fix-diff/SKILL.md) through `check-reviewer-writes.py`. Tell each leg where to save its `/tmp` state and `review_*` verdict. Hold refused writes.

## Shell portability

Use BSD/macOS and GNU/Linux common commands and flags. Avoid `date -d` and `readlink -f`.

## Dispatch the reviews

Keep discovery running while [confirmation](confirmation-pass.md) uses released slots. Track each run and retry by leg, run number, path and reviewed SHA in the same round. Serialize history updates and respect the shared worker limit.

After GO, start fresh parallel workers under [shared dispatch](../../dispatch-and-verify-agents/SKILL.md). Override nested reviewer instructions explicitly in every prompt. Include required outcomes for prior IDs. Use focused [repair scope](re-review.md).

For PR review and colleague runs, disable tooling and repository repairs before preparing inputs. Preserve the caller’s trusted execution limits.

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

- Keep inherited and uncertain findings outside the ordinary apply list. Follow [separate authorization](fix-judge.md) for inherited work. Proof findings remain report-only.
