# Prepare and dispatch review legs

## Prepare once

The GitHub adapter passes `Prepared PR snapshot: <snapshot.json>` and `Prepared CI evidence: <ci-evidence.json>` as caller context. Require the snapshot. If CI is unavailable, take the adapter's reason into the proof inventory.

1. Pin the repository root, merge base, reviewed SHA, and comparison start. Run [prepare-review-context](../../prepare-review-context/SKILL.md) to write the context.

   For incremental review, start at the last valid reviewed stamp and pass the pinned base tip as `--exclude-through`.

   For full PR review, match the adapter's snapshot URL, clone, merge base, base tip and head. Then reuse its patch with `--diff-file`.

   If the comparison is empty, carry forward any new intent finding.

2. Resolve the risk tier once. Agree on the proof and metrics inputs before scheduling work. Apply the [headroom rules](leg-dispatch-details.md#machine-headroom-before-each-leg).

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

Prepare the comment-format result once using the [leg contract](../../prepare-review-context/SKILL.md). Give each worker its prepared inputs, including any concern text.
For PRs, also give correctness-review the [plan and PR rules](intent-sources.md#4-plan-and-pr-rules-for-correctness-review). Record exact paths and run numbers before dispatch.
If evidence is missing, the worker records the gap and checks what the supplied artifacts establish.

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
