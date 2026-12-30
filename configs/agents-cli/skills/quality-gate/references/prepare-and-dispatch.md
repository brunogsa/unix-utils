# Prepare and dispatch review legs

## Prepare once

Require the GitHub adapter’s `Prepared PR snapshot: <snapshot.json>` for PRs. Add `Prepared CI evidence: <ci-evidence.json>` or its absence reason to proof.

1. Pin the repository root, merge base, reviewed SHA, and comparison start. Run [prepare-review-context](../../prepare-review-context/SKILL.md) to write the context.

   For repairs, compare against the prior revision. For separate incremental reviews, use the last valid stamp and `--exclude-through <base-tip>`.

   For full PR review, match the adapter's snapshot URL, clone, merge base, base tip and head. Then reuse its patch with `--diff-file`.

   Carry new intent findings through empty comparisons.

   For trusted local unix-utils, verify repository identity and execution authority independently. Before costly reviews run both commands from the target checkout with trusted tools outside the reviewed tree.

   ```sh
   python3 -I "$trusted_agents_cli/scripts/run-fast-checks.py" --review "$BASE" "$HEAD"
   python3 -I "$trusted_agents_cli/scripts/check-affected-python.py" "$BASE" "$HEAD"
   ```

   Pin HEAD and BASE, initially the merge base, then the preceding reviewed revision after each repair. Require both exits 0. Hold violations (1), incomplete checks (2) and other failures.

2. Resolve risk, proof and metrics inputs once. Apply [headroom rules](#machine-headroom-before-each-leg).

   Require a successful `risk-tier-file.py check` for the exact reviewed SHA, concern and evidence basis before confirming the assessment.

   Only the coordinator determines trust and full-diff risk from verified caller context. On `Unknown` retain the failed assessment and cause separately. Omit the gate decision and mutation. Hold a mandatory gate pending confirmation.

   For confirmed assessments save the metrics decision outside the repository in a regular, user-owned 0600 file without symlinks.

   `{"base":"<resolved SHA>","head":"<resolved SHA>","checkout":"<absolute root>","scope":"source-only","trusted":true,"risk":"Medium","assessment":"confirmed"}`.

   Use the original resolved root before temporary trees, actual trust boolean and confirmed Low, Medium or High.

3. Complete the inventory, receipts and baseline reproductions through [proof-review](../../proof-review/SKILL.md).

   Supply plan excerpts and planned and required scores per item. Without a plan, record the gap and use the proof catalog and risk tier.

   For PRs prefer the pinned CI bundle and fill eligible gaps through the [targeted local fallback](../../pr-review/SKILL.md).

   Prepare [source metrics](../../metrics-review/SKILL.md) once. Supply the private decision path only on confirmation. Include full PR file count and coupling. Reuse PR coverage receipts without rerunning tests.

   For trusted, confirmed Medium or High gates, [rank mutation candidates](mutation-evidence.md) before measurement.

   Before handling unavailable metrics, treat a second ranking rejection, missing confirmation on trusted gates or invalid-input exit 2 as gate errors. Keep stderr and block a pass.

4. With a plan, [scope the planned tests](leg-dispatch-details.md#scope-the-compare-plan-and-tests-leg) and prepare the [unplanned-tests input](../../compare-plan-and-tests/SKILL.md) from the pinned changes.

   Tell testing-review which tasks receive planned-test review, if any.

5. [Snapshot pending Scouts](../../scout-review/SKILL.md) once with vendor and session ID. Pin eligibility from that export.

6. Request [assertion evidence](../../testing-review/SKILL.md) once per code diff. Share success or failure across testing runs and retries.

Prepare [comment formatting](../../prepare-review-context/SKILL.md) once. Include concerns with worker inputs.

Give PR correctness reviewers the [PR rules](../SKILL.md#4-plan-and-pr-rules-for-correctness-review). Pin paths and run numbers before dispatch.

Workers record evidence gaps and check available artifacts.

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

Enforce [report-only restrictions](../../../internal-skills/review-fix-diff/SKILL.md) through `check-reviewer-writes.py`. Tell each leg where to save its `/tmp` state and `review_*` verdict. Hold refused writes.

## Shell portability

Use BSD/macOS and GNU/Linux common commands and flags. Avoid `date -d` and `readlink -f`.

## Dispatch the reviews

Keep discovery running while [confirmation](confirmation-pass.md) uses released slots. Track each run and retry by leg, run number, path and reviewed SHA in the same round. Serialize history updates and respect the shared worker limit.

After GO, start fresh parallel workers per required run under [shared dispatch](../../dispatch-and-verify-agent/SKILL.md). Override nested review instructions with assigned [repair scope](re-review.md#repair-rounds) and required ID outcomes.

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

- Collect metrics and judgment file paths, full PR file count and coupling status. Exclude advisory coupling entries from repairs.

- Collect the Scout verdict and classification. Update its tasks only after the merged verdict passes verification.
- Collect each proof verdict and evidence section. Write the proof once to the local `proof_<branch-slug>.md`, naming the commit and preserving other sections.

  For every prepared `pr-review`, keep proof in the verdict and leave local evidence files untouched.

- Exclude inherited and uncertain findings from ordinary fix selection. Require [separate authorization](fix-judge.md) for inherited work. Proof findings remain report-only.
