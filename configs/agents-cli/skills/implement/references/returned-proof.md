# Worker proof before cleanup or redispatch

## Manual proof and failing tests

### Preserve returned manual evidence

When a worker returns, resolve each reported `proof_<slug>.md` relative to its checkout.

Until 2027-03-18, also resolve the legacy names `evidence_<slug>.md`, `manual-tests-evidences.md` and `evidences/` in older checkouts.

If the worker used a separate checkout, copy the report to the delivery checkout before cleanup or retry.

Use `proof_<unit>-<task>-<attempt>.md` for legacy names or names already used for different content. Reuse identical copies on retry.

Copy linked proof files into the delivery checkout and update the copied links to resolve there. Preserve the original execution SHA, date and outcome.

Record the destination in the delivery report. If you cannot verify a source or link, keep the worker checkout and report the proof gap.

A worker using the delivery checkout can return its existing path directly.

### Preserve RED on return

- Whenever `tdd-green-coder` reports back, including retries, parallel tasks, work transferred from direct-coder and batch-end fixes, open the report's **Evidence** file immediately.

  - Read the current attempt's confirmed `=== RED ... ===` entry in `/tmp/tdd-green-coder_evidences_<run-label>.txt`.

- Capture the command, `exit:` line and failing test output per [capture storage](../SKILL.md#store-captures). Keep the RED run date and cite the corresponding GREEN commit from **Commits** once available.

  - The copy's commit stamp identifies the checkout when you copied the evidence. The entry describes the earlier failing run.

- If the confirmed entry was lost before copy, record `NOT PROVEN: RED entry - actual <N>/7 or unassessed, required <M>/7 - lost before copy`.

  - Preserve the agreed Required Score and any Actual Evidence Score that `proof-review` has independently established from surviving evidence. Pass surviving evidence for assessment if necessary.

  - For `NEVER-RED`, record why no failing run was available.

- Record each capture path or proof gap in the unit's scratchpad notes for §8.4. Keep the captured content in `proofs/`.

## When a capability is missing

If a missing capability prevents a check, file a task first. In work repositories, use `[Side][Recommended]` and a separate PR. Reserve `[Harness]` for unix-utils.

Then try the next-best proof. Record the shortfall as a nonblocking Important `NOT PROVEN` finding in the [delivery report](../../../formats/delivery-report.md#open-items). Keep checks possible only after deployment pending.

## RED, stale or missing links

  - Re-capture every `stale` item, replace its report links with the new stamp and re-check.

  - For RED proof, match the independent verifier's original failure to its pinned evidence. Verify the same case passes at final HEAD. Record both contexts and stamp the final verification.

  - If a re-run is unavailable, use `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - stale, ran against <commit>` and state why.
    - Use only an independently assessed score supported by surviving current evidence.

  - Resolve or record other checker findings before publishing the report.

- Clean up only verification worktrees and processes this run created, keeping `proofs/` and the report available.

  - Run the checker again after cleanup. Replace every occurrence of each dead link, including its changelog entry.

  - Use `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - evidence link dead after cleanup`. Use only an independently assessed score supported by surviving current evidence.
