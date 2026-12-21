# Verify landed fixes

Run once per checkout after its initial apply batches and before finalizing their landed fixes. Ordinary apply proof (§4) is required in every mode.

- As each commit lands, save its SHA and proof or gap in a `Fix verification pending` evidence line. The next run can resume without reapplying it.

- With `--no-verify-fixes`, skip the judge. Finalize normally verified fixes with no prior pending gap. If there are no landed fixes to verify and no pending gap, report `not applicable`.

## Review the current fix

Capture the branch and HEAD. Dispatch one fresh, read-only `reviewer` with the exact verdict path and heading ID, original finding, marker instruction, initial SHA, commit diff, and proof.

- Require one `sufficient` or `insufficient` ruling per finding. Ask for evidence and the smallest correction for each gap.
  - Why: worker proof covers the cases exercised. The judge checks whether those cases and the committed result satisfy the original finding.

- Validate identity, coverage, evidence, and the pinned HEAD before accepting rulings. An absent, unreadable, stale, or incomplete judgment leaves the affected landed fixes unresolved. Report the failure without redispatching the judge.

## Correct once and record the outcome

- Save the accepted ruling in the pending evidence. Before routing an
  insufficient fix through §4, record that its correction pass has started.
  Give workers the finding, initial SHA, HEAD, judge evidence and requested correction.

- When a correction returns, add its SHA and proof to the pending evidence. Verify the corrective commit and proof per finding, then finish the pass.

- Record `APPLIED` once per sufficient fix or proved correction. For a correction, cite its SHA in the outcome and retain the initial SHA and both rounds' proof below it.
  - Pin the **Fix anchor** to the SHA the outcome cites, so it shows the lines of the final fix.

- A relevant landed commit without verified apply proof leaves the finding unresolved. Include it in the same failure path as an unresolved judge ruling or correction.

- For an unresolved finding, retain its mark. Update `Fix verification pending` and report its SHAs and remaining gap. Leave the final verdict outcome and learning record open.

- Send each new scout returned by a judge or worker directly to the session TaskList. Keep its TaskList ID in the report.

## Resume pending fixes

On retry, inspect the listed commits and current diff. Dispatch a fresh first fix only if those changes are absent. Recheck ordinary apply proof of surviving work.

If a correction pass started, recheck its commit and ordinary proof. Preserve an unresolved outcome if that evidence is missing. A resumed correction gets no further judge or corrective dispatch.

For initial fixes still present, reuse a valid recorded ruling. If verification is enabled, judge initial fixes that have proof but lack a usable ruling.
Start a corrective pass for an unresolved gap only if none has started. Replace pending evidence when the finding closes.

## Report the result

Report `Fix verification: passed` when all judged fixes are sufficient, `corrected` when corrections resolve every gap, or `failed` when a landed fix is still unresolved.
For a successful opt-out, report `disabled` and list any corrections in the findings ledger.
Return the result, SHAs and proof to the caller. Stack and quality-gate block publication on `failed`.
