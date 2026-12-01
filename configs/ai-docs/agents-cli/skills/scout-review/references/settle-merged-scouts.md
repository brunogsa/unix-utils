# Settle merged Scouts

The caller settles exported Scouts only after successful merged-verdict verification. Return without changing the tasklist on merge failure or standalone review.

Export pending Scouts again to `<RUN_DIR>/live-open-scouts.md` immediately before settlement. An empty export means every original task is now ineligible. If export fails, leave the tasks pending. Supply an empty file to the planner for an empty or missing tasklist.

Run `python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/plan-scout-settlement.py <snapshot> <live-snapshot> <classification> <verified-verdict>`. On error, apply no changes. The planner prints an outcome per original Scout.

- Confirm each task still matches its live snapshot and is pending before applying an outcome. Use Claude Code's task tools or targeted edits to the active Codex scratchpad tasklist.

- Confirm the classified fix location at the reviewed revision before completing an already-fixed Scout. Retain the evidence in its description.

- Use Claude's `completed` or `deleted` status. In Codex update the heading and status for a completion, or remove the matching section for a deletion.

- Preserve all other entries and their IDs.

Write `<RUN_DIR>/scout-outcomes.md` once with the actual outcomes. If a task change failed or its live entry changed again, report it as kept with the reason.
