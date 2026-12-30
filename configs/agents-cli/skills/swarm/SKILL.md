---
name: swarm
description: "Use when several workers can share a goal or a pause must reach nested workers. Coordinate independent assignments, track stops and return checked results to one integration owner."
user-invocable: false
---

# Coordinate workers

The [flowchart](assets/flowchart.md) is for human readers. Never load it during execution.

Name one person or agent to integrate the result. For a plan, [implement](../implement/SKILL.md) owns acceptance, integration and publication. Workers report to that owner.

## Divide the work

List the result, paths, shared resources and prerequisites for each assignment. Include generated files, shared state and callers. Run independent work in parallel within verified capacity. Serialize conflicting edits. Hold work whose scope is unclear.

For example, before splitting two reports, the owner decides how to handle a missing measurement. Give each worker one report. The owner checks the combined result with a missing measurement and with complete data. Use [git-worktrees](../git-worktrees/SKILL.md) when workers would share an index.

Use [dispatch-and-verify-agent](../dispatch-and-verify-agent/SKILL.md) for every launch and result, including nested work. Keep one list of assignment IDs, parents, actual worker handles, subprocesses and observed outcomes. After the check passes, register the ID before calling the client. Record a failed launch even if there is no worker handle.

Before each launch, count active and pending launches against client slots, including nested workers. Give the dispatcher the remaining slots and [machine headroom](../../scripts/check-machine-headroom.py). For a plan, [implement](../implement/SKILL.md) checks readiness and headroom and runs heavy work. Return capacity changes to the owner immediately.

Share the user's [CPU budget](../../lib/machine/machine_capacity.py) across repositories and sessions. Hold heavy work immediately when N available logical CPUs is two or fewer, even with `--wait`. Otherwise leave two free. Allow `min(floor(0.75 × N), N − 2)` workers. Use `N − 2` only when Bruno explicitly says he is away.

Count each CPU worker once through exit. Descendants share the parent's slots. Let [implement](../implement/SKILL.md) coordinate heavy commands with the runner so xdist reuses its allocation. Release unused claims on launch failure. Queue excess work and recheck capacity and dependencies before retrying.

Parallel assignments solve different parts of a problem. Trying competing solutions to the same problem is a race and requires explicit permission. Do not start lateral sessions or publish as a side effect of coordination.

## Return results

Verify and return each result as it arrives. A failed launch or missing evidence holds that assignment and its dependents. Preserve completed results. Continue unrelated authorized work as soon as its prerequisites pass.

For each checkout, confirm that its workers, descendants and subprocesses stopped. Report pending launches or unconfirmed stops to the owner. Withhold that checkout's release without delaying unrelated checkouts.

Give the owner the verified changes, remaining holds and evidence. Follow [dispatch-and-verify-agent](../dispatch-and-verify-agent/SKILL.md) to link retries and check each group before acceptance. Keep every attempt in the launch and pause roster. Record meaningful attempts in [session notes](../scratchpad/SKILL.md). Keep the caller’s stopping rules.

## Pause and resume

On an explicit pause, shared safety risk or uncertain impact, stop new launches. Tell each worker to stop its own work, all nested workers and all subprocesses.

Check the client’s worker list and process state against the roster, including launches in flight. Send the same stop request to each newly discovered handle and check again. Keep watching pending launches so late workers also receive the request.

Hold and report each unconfirmed stop or pending launch until you verify that all activity has ceased. A status, stop request or timeout alone cannot confirm a stop.

Run the [dispatch check](../dispatch-and-verify-agent/SKILL.md) with `paused` set to true, `assignments` and `observed`. Omit `launch` and `permissions`. Include every ID, even after a parent stops. Expect exit 1 even before the first launch with `assignments` set to `[]` and `observed` to `{}`. Acceptance stays blocked.

```json
{
  "paused": true,
  "assignments": ["api", "api/test", "docs"],
  "observed": {"api": "stopped", "api/test": "unconfirmed", "docs": "failed_launch"}
}
```

Preserve all edits, checkouts and refs. Do not commit, integrate, publish or clean up on pause. Record the reason, statuses and next step in authorized notes or, when writes are forbidden, in chat.

Resume only when authorized. Reconcile live workers, outputs and remote state before retrying. Hold uncertain work and reuse verified results once.
