# Held findings and automatic decisions

Follow the [local lifecycle](marker-lifecycle.md) for ordinary judgments and recording.

## Held findings

Hold the finding when evidence suggests the marker is wrong and the AI applied nothing. Record the evidence in the finding per `marker-lifecycle.md`. Leave the outcome unset and marker in place.

- Without `--auto`, leave the finding for the developer and report it as held, with its evidence.
  - Why: the developer decides a marker the AI doubts.

- When the developer marks a held finding in the verdict file, use the grammar to interpret and act on that mark on the next run.
  - Why: the mark is the developer's decision, so it overrides the AI's doubt.

  - Example: `AI: two threads call this` on the finding for `# AI!: drop the lock here` ends `SKIPPED (two threads call this)`, decided by `developer`, applying nothing.

  - Example: if the developer marks the same finding `AI!:`, apply it.

- Strip the marker once the marked finding's record exists, and apply nothing for a finding that already has an outcome.

## `--auto`

`/address-ai-comments --auto [<path(s)>]` runs without prompting the developer.

- Have the AI judge rule on every held finding. Keep the proposal and evidence under the original ID.
  - After [verification](marker-lifecycle.md), record APPLIED, SKIPPED (<reason>) or INVALID with `ai_judge` as decider. Remove the marker only after the record exists.
  - With `--auto`, no developer marks held findings. Waiting would block the run indefinitely.

  - Example: for `# AI!: drop the lock here` on a function that two threads call, list both callers as evidence in the finding. Send it to the judge for a ruling.

- Take the default for a setup question that has one, so `selected_reviews` is empty. Keep mandatory verification and the developer's selection through repairs.
  - Why: the skill's own default is what the developer gets by pressing enter.

- Stop the run with an error naming any setup question that has no default, such as `target path` when none was given.
  - Why: guessing the target could edit files the developer never meant.

- On that setup error, stop before writing a verdict file, changing any markers or recording any outcome.
  - Why: a run that stops on setup has decided nothing, so it leaves nothing to clean up.
