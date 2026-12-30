# Run heavy commands

Use the [current scheduler and snapshot](scheduling.md) for each launch. Run cheap checks first. Use the [task estimate](../../../formats/plan/references/plan-task-details-and-decisions.md#task-fields) for the next heavy command. In `estimates`, key each entry by task number and use positive whole numbers for CPU workers and memory in MiB. Estimate older tasks from similar work.

Add `"slot": "payments-db"` only for a check that needs exclusive access to that database. Use one [slot name](../scripts/heavy_capacity.py) across the repository’s worktrees. Unrelated checks can run together.

Keep estimates separate from `tasks` so a revised estimate leaves the assignment intact. Leave the memory floor free after accounting for other reservations. The scheduler checks [host and Linux container limits](../../../lib/machine/machine_capacity.py).

For scheduled unix-utils work, verify the assignment and [run the project tests](../../../run-tests.py) through `xdist` with an explicit worker count. The scheduler reserves slots before launch. The runner checks headroom and [pytest verifies and reuses the same slots](../../../conftest.py). Standalone runs and older snapshots without estimates let pytest claim its own slots. Set `UNIX_UTILS_AWAY=1` per command only when Bruno explicitly says he is away.

For `heavy`, keep the request’s `prs` with active PRs marked `pending`. Keep all task scopes. For each active ID in the `status` response, copy `prs[label].workers[str(id)]` into `active` once. Verify and refresh only its task tip. Include any other active workers.

The scheduler checks the saved attempt and pause state again before each launch, including retries. If a worker has stopped or been replaced, discard its queued commands.

[`heavy` uses the first helper slot](../scripts/heavy_worker.py). Serialize commands sharing that slot and verify vacancy between them. Use `cpu` for ordinary commands. Use `xdist` for the checkout’s test runner or [direct parallel pytest](../scripts/reserved_pytest.py) with the scheduler’s interpreter.

```sh
python3 "$scheduler" heavy 1 xdist -- ./configs/agents-cli/run-tests.py configs/agents-cli/tests/example.test.py -- -n 2 < "$snapshot"
python3 "$scheduler" heavy 1 cpu -- make -j2 < "$snapshot"
python=$(python3 -c 'import sys; print(sys.executable)')
"$python" "$scheduler" heavy 1 xdist -- "$python" -m pytest -n 2 tests/test_feature.py < "$snapshot"
```

Check `status: finished` and the child's `exit`. Command output goes to stderr. On `held`, report the reason and queue only the unstarted command.

If the task outgrows its estimate, pause at the next safe checkpoint. Keep the worktree and edits, release idle resources and record the revised estimate in the tasklist. Refresh the snapshot and retry with the same assignment when capacity allows. Check the previous result before retrying any interrupted command.

For `heavy` only, optional `attempts` allows 1 to 20 tries. Use positive `retry_seconds` up to 60 and `timeout_seconds` up to 120 for the headroom probe. Recheck readiness when capacity changes.
