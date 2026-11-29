# Marker lifecycle

Each code-file marker becomes one finding in a verdict file, and the marker leaves the code file only after that finding's record exists. The marks are in `../../address-verdicts/references/mark-grammar.md` and the record is in `../../address-verdicts/references/outcome-record.md`; this file adds the order of writes.

## The verdict file

- Mint the path once per run: `date "+verdict_address-ai-comments_<branch-slug>_%Y-%m-%d_%H:%M.md"`, with `<branch-slug>` the branch name with each `/` replaced by `-`.
  - Why: the `verdict_` prefix makes the skip rule in SKILL.md ignore it; `/address-verdicts` does not glob it, so this skill applies its findings itself.

- Write one finding per marker, raised by `developer`, carrying the marker's mark and text and stamped with the `git rev-parse --short HEAD` taken when the run started.
  - Why: the stamp tells a later reader which code the developer wrote the marker against.

- Set the finding's `finding_id` to `ai-marker:<repo-relative doc path>::<whitespace-normalized marker text>`, where whitespace-normalized means runs of whitespace collapsed to one space and the ends trimmed.
  - Why: the same marker re-read on a later run must produce the same id, so the latest-wins merge treats both records as one finding.

- Write the marker's text after the mark into the record's `feedback_text`.
  - Why: the improve-from-user readers match it against the transcript item's whitespace-normalized text.

- When you see evidence the marker is likely wrong while writing its finding, write that evidence into the finding and do not apply it in this run.
  - Why: the developer decides a marker the AI doubts, and the finding is where the developer reads the doubt.

## Order of writes

1. Write the finding.

2. Apply it, when it is applied this run. Commit that change alone, never with another marker's change, and record `APPLIED (<sha>)` naming that commit.

3. Pipe the finding's record to `append-learning-record.py --stamp <the finding's commit stamp>`. A failed append keeps the marker, per `../../address-verdicts/references/outcome-reopening-and-failures.md`, "Append failures".

4. Only then strip the marker line from the working tree.

- Never strip a marker before its record exists.
  - Why: a run killed between the two steps then leaves the marker in the file, and the next run still finds the work.

- When an apply commit is pushed with its marker still in it because the record write failed, name that file and the finding in the run's warning.
  - Why: the marker is then public in the pushed commit, and the warning tells the developer the next run will write the missed record and strip it.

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

Before reading new markers, check what an earlier run left behind and finish it, in this order:

1. Apply commit exists, queue record missing: append the record with `append-learning-record.py`, then strip the marker. Make no new commit for the change.
   - The record is missing when no line in the learning queue carries the marker's `finding_id`, the `ai-marker:<repo-relative doc path>::<whitespace-normalized marker text>` id built above.

2. Queue record exists, strip uncommitted: strip if still needed, and commit the removals as the run's first commit.

- Never apply a finding again once its record exists.
  - Why: the record is the proof the work is done, and a second apply would duplicate the change.
