# Triage and required planned tests

## Select candidates

Run `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-fix-apply-list.py --candidates <merged>` and save stdout to `<RUN_DIR>/judge-candidates.txt`. This excludes dropped, informational, closed and non-applicable findings. Planned tests are selected separately.

- Exit 0 with an empty result means `judge: not run (no eligible findings)`.

- A nonzero exit means `judge: FAIL (candidate selection: <reason>)`. Discard partial output and use the explicit required-test selection.

- Preserve previously marked eligible headings. Give the judge only the remaining unmarked IDs. When every candidate already has a mark, skip judge dispatch and let the scoped apply interpret those marks.

- Check each existing mark the scoped invocation would read against the candidate and required-test IDs.

  If a mark falls outside that selection, leave it intact and use the explicit required-test path.

## Dispatch the triage judge

Dispatch one fresh `agent(subAgent=reviewer, title=Verdict triage)` with the exact merged verdict path, the candidate IDs, the recorded risk tier, the reviewed SHA and `<BASE_REF>`. Give it read-only instructions:

- Judge candidates in the user-facing verdict against the code at the reviewed SHA and the applicable standards.

  Load `code-standards`, `test-standards` or the applicable lens rules. Use the [risk-tier targets](fix-selection.md), including for eligible `[scout]` findings.

- Return one decision per ID, with a proposed heading mark and a short reason.

  Use [the shared marker grammar](../../address-verdicts/references/mark-grammar.md). Use `[AI!]` or `[AI!: <instruction>]` for an agreed fix, `[AI: <note>]` for a skip, deferral or invalid finding, and `[AI?: <question>]` when a concrete question needs an answer. Give evidence for an invalid finding and a concrete reason when exceeding a target.

- Return any newly discovered Scout separately with its severity, location, impact and recommended handling. Main records it on the session TaskList through [session-work](../../session-work/references/scouts.md).

## Validate and mark

Before dispatch, capture the exact candidate heading lines. On return, check IDs against the input. Fail on a missing, extra or duplicate ID, a malformed mark, or a changed or ambiguous target heading. Re-dispatch once with the reason when the proposal is invalid. If it still fails, report `judge: FAIL (<reason>)` and use the explicit required-test selection.

After successful validation and required-test selection, add the marks after each finding number using Edit. Apply marker edits as one batch with the captured headings as match context. Leave finding bodies as written.

In the same edit, add one `## Triage marker provenance` section outside the findings, before `## Unreviewed commits`. Record only marks main added, including planned-test marks, with one bullet per heading in the form `- N: <exact bracketed marker>`. Keep decision reasons in the run ledger.

Verify that the edited heading lines and provenance rows match the proposal and the required-test marks. If the edit cannot be verified, fail triage and use explicit required-test selection. The scoped invocation reads selection and provenance from the marked verdict.

File each newly discovered Scout on the TaskList even when triage fails. Keep its text out of the verdict.

## Required planned tests

Use the exact IDs printed by `get-test-sdd-dispatch-list.py`. It omits `Unplanned tests added by the branch`, which stays in the report. On a verified auto-solve path, mark unmarked required headings `[AI!]` in the merged file.

Keep a plain `[AI!]`, or an existing fix instruction that explicitly calls for the same planned test. Treat a different or ambiguous instruction, including an `AI!` with conflicting text, as a conflict. Leave the mark intact and use only the explicit required-test selection.

On report-only, failed triage, marker conflict or merge fallback, pass only the required IDs pinned to the exact verdict path. Repeat them as `quality-gate required planned-test IDs: <ids>` in the caller context, using `<verdict-path>#N` for each.

If the selector fails or yields no IDs, dispatch nothing from that source and report the error or empty result. A planned test targeting prose still reaches `/address-verdicts`, which records its normal prose-test skip.
