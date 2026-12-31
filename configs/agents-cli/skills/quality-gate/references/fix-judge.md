# Triage and required planned tests

## Select candidates

After [confirmation](confirmation-pass.md), preserve heading IDs. Filter marks and fallback tests by caller and [repair permissions](../../dispatch-and-verify-agent/SKILL.md).

Run `~/unix-utils/configs/agents-cli/scripts/get-fix-apply-list.py --candidates <merged>` and save stdout to `<RUN_DIR>/judge-candidates.txt`. This excludes dropped, informational, closed and non-applicable findings. Planned tests are selected separately.

- Separately collect confirmed in-goal `[Pre-Existing]` IDs with base evidence, live tasks and separate repair authority. Preserve all other exclusions. Follow [item lifecycle](item-lifecycle.md) for unrelated or uncertain cases.

- Exit 0 with both pools empty means `judge: not run (no eligible findings)`.

- A nonzero exit means `judge: FAIL (candidate selection: <reason>)`. Discard partial output and use the explicit required-test selection.

- Preserve existing marks. Count every applicable fix they select. Skip the judge only when all decisions already exist. Still validate the cumulative selection.

- Check every existing mark the apply step would read against the candidate and required-test IDs.

  If a mark falls outside that selection, leave it intact and use the explicit required-test path.

## Dispatch the triage judge

Send a fresh read-only `reviewer` the merged path, unmarked candidates, separate inherited IDs, existing decisions, run ledger, risk tier, reviewed SHA and pinned `<BASE_REF>` for triage.

- Select upheld findings for repair. Preserve rulings. Hold disputes for reconciliation.

  Load `code-standards`, `test-standards` or the applicable lens rules. Apply the [patch limits](fix-selection.md) across both pools, including eligible `[scout]` findings.

- Return one decision and reason per ID. Supply a patch key, kind and supporting evidence for each selection.

  For ordinary candidates propose [AI marks](../../../formats/ai-marker.md) naming the required outcome or explaining deferral. Leave implementation to the fixer. Record inherited decisions only in the ledger. Never auto-mark `[Pre-Existing]` headings.

- Return new Scouts separately with severity, location, impact and handling. Follow [task standards](../../task-standards/SKILL.md).

## Validate and mark

Before dispatch, capture the exact candidate heading lines. On return, compare IDs against the input. Reject missing, extra or duplicate IDs, malformed marks and changed or ambiguous target headings.

Verify origin, common cause, required evidence and repair authority independently. Include [required planned tests](#required-planned-tests). Run the [cumulative check](fix-selection.md#check-every-dispatch) on the proposal and again against the actual selection before each dispatch, including retries.

Reject an invalid or over-budget proposal. Retry once with the reason. On a second failure report `judge: FAIL (<reason>)`. Keep prior dispatches and revalidate a required-only selection. Hold dispatch if validation still fails.

After validation, add marks only to ordinary candidates and authorized planned tests. Match the captured headings and edit them in one batch. Leave finding bodies unchanged.

In the same edit, add one `## Triage marker provenance` section outside the findings, before `## Unreviewed commits`.

Record [provenance](../../../formats/ai-marker.md#triage-marker-provenance) only for marks the main agent added, including planned-test marks. Keep decision reasons in the run ledger.

Verify that the edited heading lines and provenance rows match the proposal and required-test marks. If verification fails, fail triage and use explicit required-test selection.

Hold disputed IDs. Route approved inherited IDs only in authorized local auto-solve under [discovery routing](../../task-standards/SKILL.md). Branch separately from the owning base. Preserve task ID, evidence, permissions, required checks and fix review there. Exclude inherited IDs from the current branch's marked application.

File each newly discovered Scout on the TaskList even when triage fails. Keep its text out of the verdict.

## Required planned tests

For authorized local gates, filter `get-test-sdd-dispatch-list.py` IDs by repair permission. Keep `Unplanned tests added by the branch` in the report. For colleagues and `/pr-review`, select nothing. Preserve the caller's report-only and fallback restrictions.

After successful verification in auto-solve mode, add `[AI!]` only to authorized, unmarked required headings without `[Pre-Existing]` in the merged file.

Keep a plain `[AI!]` or an existing fix instruction that explicitly calls for the same planned test.
Treat different or ambiguous instructions, including an `AI!` with conflicting text, as conflicts. Leave the mark intact and use only the explicit required-test selection.

In report-only mode, or if triage fails, markers conflict or the merge falls back, pass only the required IDs tied to the exact verdict path. Recheck the [budget](fix-selection.md#check-every-dispatch) before dispatch.

Repeat them as `quality-gate required planned-test IDs: <ids>` in the caller context, using `<verdict-path>#N` for each.

If the selector fails or returns no IDs, dispatch nothing from that source and report the error or empty result.

Still send planned tests targeting prose to `/address-verdicts`, which records its usual reason for skipping them.
