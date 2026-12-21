# Marker lifecycle

Each file marker returned by [parse-ai-markers](../../parse-ai-markers/SKILL.md) becomes one finding. Remove it only after [record-learning](../../record-learning/SKILL.md) has durably recorded the result.

## The verdict file

- Create the path once per run with `date "+verdict_address-ai-comments_<branch-slug>_%Y-%m-%d_%H:%M.md"`. Replace each `/` in the branch name with `-` for `<branch-slug>`.
  - SKILL.md skips files prefixed with `verdict_`. This skill applies its own findings because this filename does not match the search patterns in `/address-verdicts`.

- Write one finding per marker, raised by `developer`. Include the original mark and text. Stamp each finding with the result of `git rev-parse --short HEAD` at run start.
  - Why: the stamp tells a later reader which code the developer wrote the marker against.

- Set `finding_id` to `ai-marker:<repo-relative doc path>::<whitespace-normalized marker text>`. Trim leading and trailing whitespace and collapse each remaining run of whitespace to one space.
  - Why: a stable ID lets the newest record replace the earlier record for the same finding.

- Write the marker's text after the mark into the record's `feedback_text`.
  - Why: the improve-from-user readers match it against the transcript item's whitespace-normalized text.

- If you find evidence that a marker may be wrong while writing its finding, include the evidence in the finding. Do not apply the request in this run.
  - Why: the developer needs that evidence to decide how to handle the marker.

## Order of writes

1. Write the finding. Obtain the [judge's ruling](judge-and-auto.md) on the answer, disposition or actual fix before finalizing the outcome.

2. If applying the finding this run, commit its change separately from all other markers. Record `APPLIED (<sha>)` with that commit.

3. Pass the finding, outcome and commit stamp to record-learning using its verdict operation. A failed append keeps the marker.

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

1. If the apply commit exists but its record is missing, reuse that commit. Send the committed outcome to record-learning. Wait for the receipt before removing the marker.
   - The record is missing when no line in the learning queue contains the marker's `finding_id` defined above.

2. If the queue record exists but the removal remains uncommitted, remove the marker if needed. Commit the removals as the run's first commit.

- Never apply a finding again once its record exists.
  - Why: the record confirms that the work is complete. Applying it again would duplicate the change.
