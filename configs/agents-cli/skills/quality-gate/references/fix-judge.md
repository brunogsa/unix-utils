# Triage and required planned tests

## Select candidates

Run `~/unix-utils/configs/agents-cli/scripts/get-fix-apply-list.py --candidates <merged>` and save stdout to `<RUN_DIR>/judge-candidates.txt`. This excludes dropped, informational, closed and non-applicable findings. Planned tests are selected separately.

- Exit 0 with an empty result means `judge: not run (no eligible findings)`.

- A nonzero exit means `judge: FAIL (candidate selection: <reason>)`. Discard partial output and use the explicit required-test selection.

- Keep existing marks on eligible headings. Give the judge only unmarked IDs. If every candidate has a mark, skip the judge and let the apply step interpret those marks.

- Check every existing mark the apply step would read against the candidate and required-test IDs.

  If a mark falls outside that selection, leave it intact and use the explicit required-test path.

## Dispatch the triage judge

Dispatch one fresh `agent(subAgent=reviewer, title=Verdict triage)` with the exact merged verdict path, candidate IDs, recorded risk tier, reviewed SHA and `<BASE_REF>`. Give it these read-only instructions.

- Judge candidates in the user-facing verdict against the code at the reviewed SHA and the applicable standards.

  Load `code-standards`, `test-standards` or the applicable lens rules. Use the [risk-tier targets](fix-selection.md), including for eligible `[scout]` findings.

- Return one decision per ID, with a proposed heading mark and a short reason.

  Use [the shared marker grammar](../../parse-ai-markers/SKILL.md). Mark an agreed fix `[AI!]` or `[AI!: <instruction>]`. Use `[AI: <note>]` for a skip, deferral or invalid finding.
  Use `[AI?: <question>]` when a concrete question needs an answer. Give evidence for an invalid finding and a concrete reason when exceeding a target.

- Return each new Scout separately with its severity, location, impact and recommended handling. The main agent routes it under [task-standards](../../task-standards/SKILL.md).

## Validate and mark

Before dispatch, capture the exact candidate heading lines. On return, compare IDs against the input. Reject missing, extra or duplicate IDs, malformed marks and changed or ambiguous target headings.
For an invalid proposal, re-dispatch once with the reason. If it still fails, report `judge: FAIL (<reason>)` and use the explicit required-test selection.

After validation and required-test selection succeed, use Edit to add marks after the finding numbers. Match the captured headings and edit them in one batch. Leave finding bodies unchanged.

In the same edit, add one `## Triage marker provenance` section outside the findings, before `## Unreviewed commits`.

Record only marks the main agent added, including planned-test marks. Use one bullet per heading in the form `- N: <exact bracketed marker>`. Keep decision reasons in the run ledger.

Verify that the edited heading lines and provenance rows match the proposal and required-test marks. If verification fails, fail triage and use explicit required-test selection.

The apply step reads the marked verdict to identify the selected findings and the marks the main agent added.

File each newly discovered Scout on the TaskList even when triage fails. Keep its text out of the verdict.

## Required planned tests

Use the exact IDs printed by `get-test-sdd-dispatch-list.py`. It omits `Unplanned tests added by the branch`, which stays in the report.

After successful verification in auto-solve mode, add `[AI!]` to unmarked required headings in the merged file.

Keep a plain `[AI!]` or an existing fix instruction that explicitly calls for the same planned test.
Treat different or ambiguous instructions, including an `AI!` with conflicting text, as conflicts. Leave the mark intact and use only the explicit required-test selection.

In report-only mode, or if triage fails, markers conflict or the merge falls back, pass only the required IDs tied to the exact verdict path.

Repeat them as `quality-gate required planned-test IDs: <ids>` in the caller context, using `<verdict-path>#N` for each.

If the selector fails or returns no IDs, dispatch nothing from that source and report the error or empty result.

Still send planned tests targeting prose to `/address-verdicts`, which records its usual reason for skipping them.
