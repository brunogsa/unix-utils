# Marker lifecycle

Before creating a finding, search earlier `review_address-ai-comments_<branch-slug>_*` files by marker path and text. Reuse matches under the [held finding rules](judge-and-auto.md#held-findings). Never create a second finding or reapply a settled outcome.

Each new file marker returned by [parse-ai-markers](../../parse-ai-markers/SKILL.md) becomes one finding. Remove it only after [record-learning](../../record-learning/SKILL.md) has durably recorded the result.

Use the read-only `resolve` operation of [record-learning](../../record-learning/SKILL.md) with the parsed mark, provenance, evidence and ruling. Record the returned outcome before stripping a resolved marker.

## Get a ruling on every finding before removing its marker

Send all questions and proposed answers to the judge together. For actions and notes, send each cluster's proposed decisions and actual changes before committing. Include decisions that require no edits.

Give the fresh read-only `reviewer` each finding ID, original mark, evidence and proposed answer or disposition. Include any developer ruling and the exact diff for any edits. Ask whether each result satisfies the request. Preserve developer attribution and follow the linked hold rules.

Coordinate [shared review](../../dispatch-and-verify-agents/SKILL.md) under [reviewer standards](../../reviewer-standards/SKILL.md) beside the verdict. Pin each marker's path, occurrence, provenance and original decision. Measure the exact answer and working diff, including local edits.

Save the pending round before discovery. Release the specialist before independent confirmation. Reuse a valid ruling once per candidate. An automatic selection cannot approve its implementation.

Follow the saved decision within the original mark's authority. Batch permitted repairs before commit. Send a fresh reviewer the prior ruling, affected callers, actual correction and proof. Require current approval and explicit closure for every gap.

Resume by ID with the saved marker, attempts, evidence and learning receipt. Hold any finding without a current pass, including a missing, stale or unreadable ruling.

Keep its marker, report the gap and omit its commit and record. Keep any unverified edits out of later commits and reviews.

- Treat `AI?` as `AI?:`. Answer in the finding with evidence. The AI judge closes it according to the grammar's `AI?:` rows.
  - Why: the answer is the developer's reply. Record it before removing the marker.

  - Example: `# AI?: does this retry re-read the config?` answered "yes" closes as `SKIPPED (retry re-reads the config)`, with `path:line` evidence below.

- Treat `AI: <note>` as the developer's note to the judge. Act on it and close the finding according to the grammar's `AI:` rows.
  - The AI judge decides between APPLIED, SKIPPED (<reason>) and INVALID.

  - Why: the judge checks whether the code supports the note before deciding what to do.

  - Example: `# AI: the cap should be 50, not 10` ends `APPLIED (<sha>)` when the judge verifies the change to 50.

  - Example: the same note ends `SKIPPED (<why the judge disagrees with the note>)` when the code shows 10 is right.

- Strip the marker only after the judge's outcome and record exist, in the order below.
  - Why: if the run stops before recording the outcome, the next run can still find the marker.

For a disputed finding or unattended run, see [held findings and automatic decisions](judge-and-auto.md).

## The verdict file

- Create the path once per run with `date "+review_address-ai-comments_<branch-slug>_%Y-%m-%d_%H:%M.md"`. Replace each `/` in the branch name with `-` for `<branch-slug>`.
  - SKILL.md skips files prefixed with `review_`. This skill applies its own findings because this filename does not match the search patterns in `/address-verdicts`.

- Write one finding per marker, raised by `developer`. Include the original mark and text. Stamp each finding with the result of `git rev-parse --short HEAD` at run start.
  - Why: the stamp tells a later reader which code the developer wrote the marker against.

- Set `finding_id` to `ai-marker:<repo-relative doc path>::<whitespace-normalized marker text>`. Trim leading and trailing whitespace and collapse each remaining run of whitespace to one space.
  - Why: a stable ID lets the newest record replace the earlier record for the same finding.

- Write the marker's text after the mark into the record's `feedback_text`.
  - Why: the improve-from-user readers match it against the transcript item's whitespace-normalized text.

- If you find evidence that a marker may be wrong while writing its finding, include the evidence in the finding. Do not apply the request in this run.
  - Why: the developer needs that evidence to decide how to handle the marker.

## Order of writes

1. Write the finding. Obtain the judge's ruling on the answer, disposition or actual fix before finalizing the outcome.

2. If applying the finding this run, commit its change separately from all other markers. Record `APPLIED (<sha>)` with that commit.

3. Pass the [learning record](../../../formats/learning-record.md) and commit stamp to record-learning using its verdict operation. A failed append keeps the marker.

4. Only then strip the marker line from the working tree.

- Never strip a marker before its record exists.
  - If the run stops before recording the outcome, the marker lets the next run find the work.

- If a failed write leaves a marker in a pushed apply commit, name the file and finding in the warning.
  - The pushed commit exposes the marker. The warning explains that the next run will write the missing record and remove the marker.

- Strip only the marker lines this run handled and touch nothing else in the file.
  - Why: the developer may have other uncommitted edits in the same file.

- Stage removals with `git-hunk stage <id> --include-matching <pattern>`. Match only marker lines. Rerun `git-hunk list` after every partial stage.
  - Why: hunk IDs change after each stage, so an old ID can name a different hunk.

## Run end

- Commit all marker removals together after the last apply commit. Keep removals out of each apply commit.
  - Why: you can then revert each fix independently.

- Skip the removal commit for any marker that was never committed.
  - Why: removing a marker added since HEAD leaves no change to commit for that line.

## Recover an interrupted run at startup

Before reading new markers, complete any work an interrupted run left behind in the following order.

1. If the apply commit exists but its record is missing, check the saved pass against that commit and proof. Reconcile gaps before recording.
   - Reuse the verified commit, send its outcome to record-learning and await the receipt before removing the marker.
   - The record is missing when no line in the learning queue contains the marker's `finding_id` defined above.

2. If the queue record exists but the removal remains uncommitted, remove the marker if needed. Commit the removals as the run's first commit.

- Never apply a finding again once its record exists.
  - Why: the record confirms that the work is complete. Applying it again would duplicate the change.
