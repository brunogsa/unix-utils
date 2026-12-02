# Judge, held findings and `--auto`

This file adds how the AI judge closes a code-file marker's finding, what happens to a held finding, and what `--auto` changes.

Follow the [local lifecycle](marker-lifecycle.md). Use the read-only `resolve` operation of [record-finding-outcome](../../record-finding-outcome/SKILL.md) with the parsed mark, provenance, evidence and ruling. Record the returned outcome before stripping a resolved marker.

## The judge closes every finding before its strip

- Read an `AI?` marker as `AI?:` and answer it in the finding, with evidence, then close it as the grammar's `AI?:` rows say, decided by the AI judge.
  - Why: the answer is the developer's reply, and the marker may leave only once that reply and its record exist.

  - Example: `# AI?: does this retry re-read the config?` answered "yes" closes as `SKIPPED (retry re-reads the config)`, with `path:line` evidence below.

- Read an `AI: <note>` marker as the developer's note to the judge: act on the note, then close the finding per the grammar's `AI:` rows.
  - The outcome is APPLIED, SKIPPED (<reason>) or INVALID, decided by the AI judge.

  - Why: a note is not an instruction to apply blindly, so the judge weighs it against the code first.

  - Example: `# AI: the cap should be 50, not 10` ends `APPLIED (<sha>)` when the judge changes the cap.

  - Example: the same note ends `SKIPPED (<why the judge disagrees with the note>)` when the code shows 10 is right.

- Strip the marker only after the judge's outcome and record exist, as `marker-lifecycle.md` orders.
  - Why: a run killed before the record leaves the marker, so the next run still finds the work.

## Held findings

A held finding is one where the AI wrote evidence because the marker looked wrong, and applied nothing (see `marker-lifecycle.md`). It has no outcome, and its marker stays in the code file.

- Without `--auto`, leave the finding for the developer and report it as held, with its evidence.
  - Why: the developer decides a marker the AI doubts.

- When the developer marks a held finding in the verdict file, read that mark by the grammar on the next run and act on it.
  - Why: the mark is the developer's decision, so it overrides the AI's doubt.

  - Example: `AI: two threads call this` on the finding for `# AI!: drop the lock here` ends `SKIPPED (two threads call this)`, decided by `developer`, applying nothing.

  - Example: marked `AI!:` instead, the same finding is applied.

- Never convert a marker that already has a finding in the verdict file.
  - Look for the earlier `verdict_address-ai-comments_<branch-slug>_*` file first, match markers by file and text, and write no second finding for a match.

  - Why: a second finding for one marker would hold two records for one decision.

- Strip the marker once the marked finding's record exists, and apply nothing for a finding that already has an outcome.

## `--auto`

`/address-ai-comments --auto [<path(s)>]` runs with no question to the developer.

- Let the AI judge rule every held finding as APPLIED, SKIPPED (<reason>) or INVALID, with `ai_judge` as decider, then strip its marker once the record exists.
  - Why: under `--auto` nobody is there to mark the finding, and a held finding would block the run forever.

  - Example: `# AI!: drop the lock here` on a function two threads call is converted, the two callers are written into the finding as evidence, and the judge rules it.

- Take the default for a setup question that has one, so the tails toggle is off.
  - Why: the skill's own default is what the developer gets by pressing enter.

- Stop the run with an error naming any setup question that has no default, such as `target path` when none was given.
  - Why: guessing the target could edit files the developer never meant.

- Make that stop before anything is written: no verdict file, no marker touched and no record.
  - Why: a run that stops on setup has decided nothing, so it leaves nothing to clean up.
