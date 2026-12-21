# Verify landed fixes

Run this check once per checkout after the first batches of fixes and before finalizing those commits. Every mode still requires the proof in §4.

- As each commit lands, save its SHA and proof or gap in a `Fix verification pending` evidence line. The next run can resume without reapplying it.

- With `--no-verify-fixes`, skip the judge. Finalize fixes that passed the normal checks and have no earlier unresolved gap.

  If no commits need verification and no gap remains, report `not applicable`.

## Review the current fix

Capture the branch and HEAD. Dispatch one fresh, read-only `reviewer` with the exact verdict path and heading ID, original finding, marker instruction, initial SHA, commit diff, and proof.

- Require one `sufficient` or `insufficient` ruling per finding. Ask for evidence and the smallest correction for each gap.
  - Workers provide evidence for the cases they checked. The judge checks whether those cases and the committed fix satisfy the original finding.

- Before accepting rulings, verify identity, coverage, evidence and the recorded HEAD. If a ruling is missing, unreadable, stale or incomplete, leave the affected fixes unresolved.

  Report the failure without starting another judge.

## Correct once and record the outcome

- Save the accepted ruling with the pending evidence. Before sending an insufficient fix through §4, record that its correction has started.

  Give workers the finding, initial SHA, HEAD, judge's evidence and requested correction.

- When a correction returns, add its SHA and proof to the pending evidence. Verify the corrective commit and proof per finding, then finish the pass.

- Record `APPLIED` once per sufficient fix or proved correction. For a correction, cite its SHA in the outcome and retain the initial SHA and both rounds' proof below it.
  - Pin the **Fix anchor** to the SHA the outcome cites, so it shows the lines of the final fix.

- If a relevant commit lacks verified proof, leave the finding unresolved. Treat it like an unresolved judge ruling or correction.

- For an unresolved finding, retain its mark. Update `Fix verification pending` and report its SHAs and remaining gap. Leave the final verdict outcome and learning record open.

- Send each new scout returned by a judge or worker directly to the session TaskList. Keep its TaskList ID in the report.

## Resume pending fixes

On retry, inspect the listed commits and current diff. Request a new initial fix only if those changes are absent. Recheck the ordinary proof for changes still present.

If a correction started, recheck its commit and ordinary proof. Keep the finding unresolved if evidence is missing. Never send a resumed correction for another judgment or correction.

For initial fixes still present, reuse a valid recorded ruling. If verification is enabled, judge initial fixes that have proof but lack a usable ruling.
Start a corrective pass for an unresolved gap only if none has started. Replace pending evidence when the finding closes.

## Report the result

Report `Fix verification: passed` when all judged fixes are sufficient, `corrected` when corrections resolve every gap, or `failed` when a landed fix is still unresolved.

For a successful opt-out, report `disabled` and list any corrections alongside the findings.
Return the result, SHAs and proof to the caller. Stack and quality-gate block publication on `failed`.
