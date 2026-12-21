# Verify findings and fixes

Run this check once per checkout after the initial batches, before finalizing outcomes. Every mode still requires the proof in §4. For a [PR handoff](pr-comments-handoff.md), the caller runs this check with the replies.

For each new commit, save its SHA and proof or gap in a `Fix verification pending` evidence line. The next run can resume without reapplying the fix.

## Review each selected finding

Record the branch and HEAD. Dispatch one fresh, read-only `reviewer`. For each finding, send the exact verdict path and heading ID, original finding, marker instruction and evidence. For fixes, include the initial SHA, commit diff and proof.

- Include proposed answers, skips and invalid rulings, even when the batch produced no diff. Check that each resolves the finding and respects the developer's instructions.

  If nothing changed, reuse the fresh selection judge's answer or ruling when evidence supports it. A decision to apply never verifies the resulting fix.

- If an answer or decision is insufficient, keep the mark and report the gap without recording an outcome. Otherwise, follow §5 and the [reopening rules](outcome-reopening-and-failures.md).

- Require one `sufficient` or `insufficient` ruling per finding. Ask for evidence and the smallest correction for each gap.
  - Workers provide evidence for the cases they checked. The judge checks whether those cases and the committed fix satisfy the original finding.

- Before accepting rulings, verify identity, coverage, evidence and the recorded HEAD. If a ruling is missing, unreadable, stale or incomplete, leave the affected fixes unresolved.

  Report the affected findings as failures without starting another judge.

## Correct once and record the outcome

- Save the accepted ruling with the pending evidence. Before sending an insufficient fix back through §4, record that its correction has started.

  Give workers the finding, initial SHA, HEAD, judge's evidence and requested correction.

- When a correction returns, add its SHA and proof to the pending evidence. Verify the corrective commit and proof per finding, then finish the pass.

- Record `APPLIED` once per sufficient fix or verified correction. For a correction, cite its SHA in the outcome. Keep the initial SHA and proof from both rounds below it.
  - Pin the **Fix anchor** to the SHA the outcome cites, so it shows the lines of the final fix.

- If a relevant commit lacks verified proof, leave the finding unresolved. Treat it like an unresolved judge ruling or correction.

- For an unresolved finding, retain its mark. Update `Fix verification pending` and report its SHAs and remaining gap. Leave the final verdict outcome and learning record open.

- Send each new scout returned by a judge or worker directly to the session TaskList. Keep its TaskList ID in the report.

## Resume pending fixes

On retry, inspect the listed commits and current diff. Request a new initial fix only if those changes are absent. Recheck the ordinary proof for changes still present.

If a correction started, recheck its commit and ordinary proof. Keep the finding unresolved if evidence is missing. Never send a resumed correction for another judgment or correction.

For initial fixes still present, reuse a valid recorded ruling. Judge initial fixes that have proof but lack a usable ruling.
Start a corrective pass for an unresolved gap only if none has started. Replace pending evidence when the finding closes.

## Report the result

Report `Fix verification: passed` when all judged results are sufficient, `corrected` when corrections resolve every gap, or `failed` when a ruling or fix remains unresolved.

Report `not applicable` only when nothing required judgment.

Return the result, SHAs and proof to the caller. Stack mode and quality-gate block publication on `failed`.
