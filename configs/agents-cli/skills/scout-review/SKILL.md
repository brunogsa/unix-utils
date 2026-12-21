---
name: scout-review
description: "Review pending Scouts and write a verdict. Settlement updates the tasklist for a verified verdict. Use for /scout-review, 'turn my Scouts into findings', or the quality-gate Scout leg."
---

# Scout review

Review pending Scouts. Record actionable findings that serve the branch's goal in a verdict. Use the running CLI and its current session tasklist.

## 1. Prepare the inputs

Reuse the current CLI, session ID, run directory, reviewed changes, intent, and Scout snapshot that quality-gate supplies. If the caller reports an empty snapshot, return that result.

For a standalone review, create a new scratchpad run directory. Prepare the base, reviewed changes, and intent with [prepare-review-context](../prepare-review-context/SKILL.md). Read [tasklist rules](../tasklist/SKILL.md) for the running CLI.

Export pending Scouts once. Use the session ID from the active CLI and specify its vendor explicitly.

```sh
python3 ~/unix-utils/configs/agents-cli/scripts/export-open-scouts.py \
  --vendor <claude-or-codex> <session-id> <run-dir>/open-scouts.md
```

- Exit 0 with a positive count means the snapshot is ready. A zero count means there are no pending Scouts.

- Exit 3 means the session lacks a tasklist. Report the missing source.

- Any other nonzero exit means export failed. Report the exit and stderr as a failed review.

## 2. Review the snapshot

For a standalone run, dispatch one fresh `reviewer` to review the prepared snapshot. In quality-gate, the assigned reviewer performs this step directly. Follow [Classify and render](references/classify-and-render.md).

## 3. Return the verdict

Verify that the worker supplied both the findings and the classification files. Report their paths and the exported, in-goal, and off-goal counts. A missing file is a failed review.

Leave existing Scout entries untouched during standalone review.

If asked to settle Scouts, use the verified merged verdict and matching Scout classifications. Follow [settlement](references/settle-merged-scouts.md) to update the tasklist and return task IDs with their final states.

## Flowchart (human-facing)

[Scout review flowchart](assets/flowchart.md) is for human readers. Do not load it during a run.
