# Run heavy commands

Use the [current scheduler](scheduling.md) for each launch. Run cheap checks first. Copy the [task estimate](../../../formats/plan/references/plan-task-details-and-decisions.md#task-fields) for the next heavy command into the [worker snapshot](../../../formats/worker-estimates.md). Estimate older tasks from similar work.

Use one [slot name](../scripts/heavy_capacity.py) across the repository's worktrees when a command requires exclusive access. Even full unix-utils suites can overlap when resources permit.

## Check capacity

Include baseline and final checks in the user's shared budget across repositories and sessions. Use [run-tests.py](../../../run-tests.py) for unix-utils tests. For other standalone commands, [request capacity](../../../scripts/run-with-capacity.py) with estimates for the whole process tree. Adjust both numbers to the command.

```sh
python3 ~/unix-utils/configs/agents-cli/scripts/run-with-capacity.py --cpu 1 --memory-mib 512 -- COMMAND
```

The [headroom probe](../../../scripts/check-machine-headroom.py) reports a stateless ceiling in `machine_offer`. It grants no slots. With N available logical CPUs, hold heavy work immediately at N ≤ 2, even with `--wait`.

Otherwise leave two CPUs free. Allow `min(floor(0.75 × N), N − 2)` workers. Set `UNIX_UTILS_AWAY=1` per command only when Bruno explicitly says he is away. This allows `N − 2` workers.

Check live available RAM against the memory floor plus the command estimate. The [capacity check](../../../lib/machine/machine_capacity.py) accounts for Linux container limits. It reserves no memory.

Read `task_allowance` for the task limit and `granted_workers` for the actual allocation. Compare `lock_wait_ms` for contention on the decision lock with `capacity_wait_ms` for other retries.

The user-wide decision lock is nonblocking. Probe, wait and launch outside it. Release partial claims before retrying with bounded random delays. The OS releases locks after a crash when the last holder closes its descriptor.

## Launch scheduled commands

For scheduled unix-utils tests, verify the assignment and use its own checkout runner. Include the task's estimate for both the runner and direct pytest, even for serial execution. Pass an explicit worker count after the runner's `--` or directly to pytest. Use `-n0` with `cpu` for serial execution.

[Pytest reuses the scheduler's slots](../../../conftest.py) within the task allowance. A smaller configured worker limit wins.

Compare `requested_workers` and `estimated_workers` with the runner's `CAPACITY` line for grants and waits. Once the tasks finish, keep their estimates for [shared checks](../../proof-review/SKILL.md).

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

If the task outgrows its estimate, pause at the next safe checkpoint. Keep the worktree and edits, release idle resources and revise the task estimate in the tasklist and snapshot. Check the previous result before retrying with the same assignment when capacity allows.

For `heavy` only, optional `attempts` allows 1 to 20 tries. Use positive `retry_seconds` up to 60 and `timeout_seconds` up to 120 for the headroom probe. Recheck readiness when capacity changes.

## Design references

[Bazel local resources](https://bazel.build/reference/command-line-reference#flag--local_resources) and [Ninja pools](https://ninja-build.org/manual.html#_pools) describe resource limits. See [pytest-xdist](https://pytest-xdist.readthedocs.io/en/stable/distribution.html) for worker counts and the [Linux](https://man7.org/linux/man-pages/man2/flock.2.html) and [Apple](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/flock.2.html) manuals for file locks.
