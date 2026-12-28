# Settle merged Scouts

Update exported Scout tasks only after the caller verifies the merged verdict. If the merge fails or the review runs standalone, return without changing the tasklist.

Export pending Scouts again to `<RUN_DIR>/live-open-scouts.md` immediately before updating tasks. If the export is empty, none of the original tasks qualify for an update.

If export fails, leave the tasks pending. Supply an empty file to the planner for an empty or missing tasklist.

Run `python3 ~/unix-utils/configs/agents-cli/scripts/plan-scout-settlement.py <snapshot> <live-snapshot> <classification> <verified-verdict>`. On error, apply no changes. The planner prints an outcome per original Scout.

- Confirm each task still matches its live snapshot and is pending before applying an outcome.

- Override proposed deletions with `kept` for off-goal, uncertain or inherited Scouts, including merged duplicates and tasks with a run ID. Check classification evidence and the verdict's `[Pre-Existing]` tag.

- Keep inherited tasks pending through selection and deferral. Require evidence of an approved, verified separate repair or a verified authorized offload before closing them under [task standards](../../task-standards/SKILL.md).

- Before completing an already-fixed Scout, verify the fix at the location listed in the classification for the reviewed revision. Keep the evidence in the task description.

- Use Claude's task tools to set `completed` or `deleted`.

- In Codex, run `run-tasklist.py done <id>` for a completion or `run-tasklist.py drop <id>` for a deletion using the matching task's ID.

- Preserve all other entries and their IDs.

Write `<RUN_DIR>/scout-outcomes.md` once with the actual outcomes. If a task change failed or its live entry changed again, report it as kept with the reason.
