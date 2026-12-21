# Delivery evidence

Keep proof at the delivery checkout root so it survives cleanup and later sessions.

## Preserve returned manual evidence

When a worker returns, resolve each reported `proof_<slug>.md` relative to its checkout.
Until 2027-03-18, also resolve the legacy names `evidence_<slug>.md`, `manual-tests-evidences.md` and `evidences/` in older checkouts.

If the worker used a separate checkout, copy the report to the delivery checkout before cleanup or retry.
Use `proof_<unit>-<task>-<attempt>.md` for legacy names or names already used for different content. Reuse identical copies on retry.

Copy linked proof files into the delivery checkout and update the copied links to resolve there. Preserve the original execution SHA, date and outcome.
Record the destination in the delivery report. If you cannot verify a source or link, keep the worker checkout and report the proof gap.
A worker using the delivery checkout can return its existing path directly.

## Preserve RED on return

- Whenever `tdd-green-coder` reports back, including retries, parallel tasks, work transferred from direct-coder and batch-end fixes, open the report's **Evidence** file immediately.

  - Read the current attempt's confirmed `=== RED ... ===` entry in `/tmp/tdd-green-coder_evidences_<run-label>.txt`.

- Capture the command, `exit:` line and failing test output as described below. Keep the RED run date and cite the corresponding GREEN commit from **Commits** once available.

  - The copy's commit stamp identifies the checkout when you copied the evidence. The entry describes the earlier failing run.

- If the confirmed entry was lost before copy, record `NOT PROVEN: RED entry - actual <N>/7 or unassessed, required <M>/7 - lost before copy`.

  - Preserve the agreed Required Score and any Actual Evidence Score that `proof-review` has independently established from surviving evidence. Pass surviving evidence for assessment if necessary.

  - For `NEVER-RED`, record why no failing run was available.

- Record each capture path or proof gap in the unit's scratchpad notes for §8.4. Keep the captured content in `proofs/`.

## Store captures

- Read `git rev-parse --short=7 HEAD` and use the first seven hex characters.

  - Append `-dirty` if `git status --porcelain --untracked-files=no` is non-empty in the checkout where the proof was captured.

- Write to `proofs/<slug>/<commit7>[-dirty]-<what>-<session8>.<ext>` in the delivery checkout.

  - Use the first eight characters of the writing session ID and a distinct filesystem-safe `what` per proof and attempt.

  - In a parallel wave, stamp the worker checkout before cleanup and save the copy in the delivery checkout.

  - Keep the directory untracked.

- Before writing any bytes, mask tokens, authorization and cookie headers, secrets and PII in the stream or in memory.

  - Inspect the masked content before saving it. Keep commands, exit codes and test names so the sanitized entry still shows what ran.

## Write the delivery report

- At §8.4, write untracked `delivery-report_<slug>.md` in English at the delivery checkout root. Use a distinct delivery slug per PR.

  - Start with `## Changelog` and one `<path:line> - <behavior change> - proof: <link or pending line>` bullet per change.

  - A prose-only change with unchanged flow can cite its changed `path:line` as evidence for score 2/7.

- Below the changelog, give each agreed proof item its result, Planned Evidence Score, Required Score, Actual Evidence Score, commit stamp and a relative link to its full capture in `proofs/`.

  - Pass each runnable item and its collected evidence to `proof-review`. Copy its independently assessed Actual Evidence Score.
    - If unavailable, record `unassessed`. A score below the required score or an unavailable assessment remains `NOT PROVEN`.

  - Keep checks that run only after merge, including stage and production checks, `PENDING AFTER DEPLOY` until runnable.
    - Record their required score, owner and timing. For an unscored action, record only the action, owner and timing.

  - A TDD item links the RED entry and cites its GREEN commit.

  - Put `NOT PROVEN` and `PENDING AFTER DEPLOY` proof lines in fenced blocks dated YYYY-MM-DD.

- From the delivery checkout, run `python3 <implement-skill-dir>/scripts/check-delivery-report.py delivery-report_<slug>.md`.

  - Re-capture every `stale` item, replace its report links with the new stamp and re-check.

  - For RED proof, reproduce the failure before the fix in isolation and verify the test passes at final HEAD. Record both contexts and stamp the final verification.

  - If a re-run is unavailable, use `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - stale, ran against <commit>` and state why.
    - Use only an independently assessed score supported by surviving current evidence.

  - Resolve or record other checker findings before publishing the report.

- Clean up only verification worktrees and processes this run created, keeping `proofs/` and the report available.

  - Run the checker again after cleanup. Replace every occurrence of each dead link, including its changelog entry.

  - Use `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - evidence link dead after cleanup`. Use only an independently assessed score supported by surviving current evidence.
