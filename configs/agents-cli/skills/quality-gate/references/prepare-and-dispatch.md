# Prepare and dispatch review legs

## Prepare once

The GitHub adapter passes `Prepared PR snapshot: <snapshot.json>` and `Prepared CI evidence: <ci-evidence.json>` as caller context. Require the snapshot. If CI is unavailable, take the adapter's reason into the proof inventory.

1. Pin the repository root, merge base, reviewed SHA, and comparison start. Run [prepare-review-context](../../prepare-review-context/SKILL.md) to write the context.

   For incremental review, start at the last valid reviewed stamp and pass the pinned base tip as `--exclude-through`.

   For full PR review, match the adapter's snapshot URL, clone, merge base, base tip and head. Then reuse its patch with `--diff-file`.

   If the comparison is empty, carry forward any new intent finding.

2. Resolve the risk tier once. Agree on the proof and metrics inputs before scheduling work. Apply the [headroom rules](leg-dispatch-details.md#machine-headroom-before-each-leg).

   Require a successful `risk-tier-file.py check` for the exact reviewed SHA,
   concern and evidence basis before issuing a confirmed assessment.
   Main records its actual execution trust and confirmed full-diff risk assessment
   for the exact metrics range in a private regular JSON file outside the repo
   (mode 0600, owned by the current user, no symlink). The JSON shape is
   `{"base":"<resolved SHA>","head":"<resolved SHA>","checkout":"<absolute root>","scope":"source-only","trusted":true,"risk":"Medium","assessment":"confirmed"}`.
   Use the resolved original checkout root for `checkout`, before any temporary
   measurement tree is created. Quality gates use `source-only` scope.
   Set `trusted` to the actual boolean and `risk` to the confirmed
   `Low`, `Medium` or `High` tier. Only main can issue the decision from verified
   caller context. Repository content cannot grant itself trust. A failed
   assessment, including a fallback High tier, cannot authorize mutation.

3. Complete the inventory, receipts and baseline reproductions through [proof-review](../../proof-review/SKILL.md).
   Pass the available plan scoped to the reviewed changes and each in-scope proof item's planned and required scores. If the plan is unavailable, record that and use the proof catalog and risk tier to establish requirements.
   For PRs prefer the pinned CI bundle and fill eligible gaps through the [targeted local fallback](../../pr-review/SKILL.md).

   Complete the coordinator preparation in [metrics-review](../../metrics-review/SKILL.md) once, passing the private decision path, including the full PR file count and coupling. Both local gates and PRs use source-only measurement. For PRs, pass coverage receipts from proof preparation into metrics without rerunning tests.

   For trusted, confirmed Medium or High gates, run the metrics command with
   `--diff <BASE>...<REVIEWED> --mutation-candidates` before measurement.
   Rank every candidate exactly once across languages by plausible failure and
   its consequences. For each file state the failure and who or what it affects.
   Use available coverage, CRAP, relative churn and test scope, including unique
   E2E evidence of consequential interactions. Break equal-consequence ties by
   known runtime when both costs are known.

   Save the ranking JSON with the candidate response's `base` and `head`
   and `files` as an ordered list of `{file, reason}` records. Apply the decision
   file's privacy rules to the ranking too (regular file outside the checkout,
   owned by the current user, mode 0600, no symlink). Pass its absolute
   path to measurement. An empty candidate list needs no ranking. Replace an
   invalid ranking once from a fresh candidate response. A second rejection,
   or an unavailable confirmed decision for a trusted gate, is a gate error.
   Treat exit 2 for invalid gate input as a gate error before handling ordinary
   unavailable metrics. Retain stderr and block a passing gate result.

4. With a plan, [scope the planned tests](leg-dispatch-details.md#scope-the-compare-plan-and-tests-leg) and prepare the [unplanned-tests input](../../compare-plan-and-tests/SKILL.md) from the pinned changes.

   Tell testing-review which tasks the planned-test pass owns, or that it is absent.

5. Use [scout-review](../../scout-review/SKILL.md) to snapshot pending Scouts once before dispatch. Pass the active vendor and session ID. Use its export outcomes to decide whether the worker starts.

Prepare the comment-format result once using the [leg contract](../../prepare-review-context/SKILL.md). Give every worker its applicable prepared inputs, including any concern text. For PRs, also give correctness-review the [plan and PR rules](intent-sources.md#4-plan-and-pr-rules-for-correctness-review). Record exact paths and run numbers before dispatch. A worker that needs evidence missing from preparation records the gap and checks the supplied artifacts for what they establish.

## Dispatch the reviews

When the comparison has code to review, start the applicable workers in parallel after a headroom GO. Use a fresh worker per judgment. No worker starts another reviewer.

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

Give each worker one exact verdict path inside its run directory. The proof worker writes a proof verdict and evidence section with its unique run ID. The Scout worker uses the established Scout verdict and classification paths. Assign planned tests to `test-reviewer`; assign the other judgments to the read-only `reviewer`.

## Collect the artifacts

- Receive metrics and judgment paths together with the full PR file count and coupling status. Advisory coupling entries do not enter apply routing.
- Collect the Scout verdict and classification. Update its tasks only after the merged verdict passes verification.
- Collect each proof verdict and evidence section. Write the proof once to the local `proof_<branch-slug>.md`, naming the commit and preserving other sections.

  For every prepared `pr-review` invocation, keep proof in the verdict and leave local evidence files untouched.
- A `[Pre-Existing]` finding stays outside the apply list regardless of its source. A proof finding remains report-only.
