# Marker lifecycle

Each file marker returned by [parse-ai-markers](../../parse-ai-markers/SKILL.md) becomes one finding. Remove it only after [record-learning](../../record-learning/SKILL.md) has durably recorded the result.

## The verdict file

- Create the path once per run with `date "+verdict_address-ai-comments_<branch-slug>_%Y-%m-%d_%H:%M.md"`. Replace each `/` in the branch name with `-` for `<branch-slug>`.
  - SKILL.md skips files prefixed with `verdict_`. This skill applies its own findings because this filename does not match the search patterns in `/address-verdicts`.

- Write one finding per marker, raised by `developer`, carrying the marker's mark and text and stamped with the `git rev-parse --short HEAD` taken when the run started.
  - Why: the stamp tells a later reader which code the developer wrote the marker against.

- Set the finding's `finding_id` to `ai-marker:<repo-relative doc path>::<whitespace-normalized marker text>`, where whitespace-normalized means runs of whitespace collapsed to one space and the ends trimmed.
  - Why: rereading a marker must produce the same id, so the newest record replaces the earlier record for that finding.

- Write the marker's text after the mark into the record's `feedback_text`.
  - Why: the improve-from-user readers match it against the transcript item's whitespace-normalized text.

- When you see evidence the marker is likely wrong while writing its finding, write that evidence into the finding and do not apply it in this run.
  - Why: the developer decides a marker the AI doubts, and the finding is where the developer reads the doubt.

## Order of writes

1. Write the finding. Obtain the [judge's ruling](judge-and-auto.md) on the answer, disposition or actual fix before finalizing the outcome.

2. If applying the finding this run, commit its change separately from all other markers. Record `APPLIED (<sha>)` with that commit.

3. Pass the finding, outcome and commit stamp to record-learning using its verdict operation. A failed append keeps the marker.

4. Only then strip the marker line from the working tree.

- Never strip a marker before its record exists.
  - If the run stops before recording the outcome, the marker lets the next run find the work.

- When an apply commit is pushed with its marker still in it because the record write failed, name that file and the finding in the run's warning.
  - The pushed commit exposes the marker. The warning explains that the next run will write the missing record and remove the marker.

- Strip only the marker lines this run handled and touch nothing else in the file.
  - Why: the developer may have other uncommitted edits in the same file.

- Stage a strip with `git-hunk stage <id> --include-matching <pattern>`, where the pattern matches only marker lines, and re-run `git-hunk list` after every partial stage.
  - Why: hunk ids change after each stage, so an old id can name a different hunk.

## Run end

- Commit every marker stripped this run in one commit after the last apply commit, so no apply commit holds a marker line.
  - Why: each apply commit then holds only its own change, which keeps it revertable alone.


- Make no strip commit for a marker that was never committed.
  - Why: a marker written since HEAD is simply gone from the tree, and no commit has it.

## Run start: finish a killed run's leftovers

Before reading new markers, complete any work an interrupted run left behind in the following order.

1. When the apply commit exists and its record is missing, pass the committed outcome to record-learning and strip the marker after receiving its receipt. Reuse the apply commit.
   - The record is missing when no line in the learning queue carries the marker's `finding_id`, the `ai-marker:<repo-relative doc path>::<whitespace-normalized marker text>` id built above.

2. If the queue record exists but the removal remains uncommitted, remove the marker if needed. Commit the removals as the run's first commit.

- Never apply a finding again once its record exists.
  - Why: the record is the proof the work is done, and a second apply would duplicate the change.
