---
name: scout-review
description: "Turn pending tasklist Scouts tied to the reviewed change into a verdict. Use for /scout-review, 'turn my Scouts into findings', or the quality-gate Scout leg."
---

# Scout review

Review pending Scouts and retain actionable in-goal findings in a verdict. Use the running CLI and its current session tasklist.

## 1. Prepare the inputs

Quality-gate supplies the current CLI, session ID, run directory, reviewed changes, resolved intent, and Scout snapshot. Reuse the supplied inputs. If the caller supplied an empty snapshot outcome, return that outcome.

For a standalone review, create a new scratchpad run directory. Prepare the base, reviewed changes, and intent with [review-common](../review-common/SKILL.md). Read [tasklist rules](../session-work/references/tasklists.md) for the running CLI.

Snapshot pending Scouts once. Use the session ID from the active CLI and pass its vendor explicitly:

```sh
python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/export-open-scouts.py \
  --vendor <claude-or-codex> <session-id> <run-dir>/open-scouts.md
```

- Exit 0 with a positive count means the snapshot is ready. A zero count means there are no pending Scouts.

- Exit 3 means the session lacks a tasklist. Report the missing source.

- Any other nonzero exit means export failed. Report the exit and stderr as a failed review.

## 2. Review the snapshot

In a standalone run dispatch one fresh `reviewer` on the prepared snapshot. In quality-gate the assigned reviewer performs this step directly. Follow [Classify and render](references/classify-and-render.md).

## 3. Return the verdict

Verify that the worker supplied both the findings and the classification files. Report their paths and the exported, in-goal, and off-goal counts. A missing file is a failed review.

Standalone review leaves the tasklist untouched. A caller can use [Settle merged Scouts](references/settle-merged-scouts.md) when it has verified its merged verdict.

## Flowchart (human-facing)

[Scout review flowchart](assets/flowchart.md) is for human readers. Do not load it during a run.
