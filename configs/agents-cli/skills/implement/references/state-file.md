# State-file schema

Read this when SKILL.md §2.3 creates each unit's JSON state file or when you need the definition of a field a script or hook uses.

## Shape

Each state file has exactly this shape:

```json
{
  "version": 4,
  "session_id": "<session_id>",
  "slug": "<slug>",
  "pr_label": "",
  "phase": "tasks",
  "start_sha": "<HEAD before this run touched anything>",
  "batch_base_sha": "",
  "base": { "ref": "<Git ref chosen in pre-flight>", "branch_override": null },
  "tasks": [{ "id": "1", "status": "pending", "depends_on": [], "branch": "", "worktree_path": "" }],
  "attempts": [],
  "gate_dispatches": 0,
  "baseline": { "log_path": "", "failures": [], "inventory": [] },
  "repo_green_gate": { "wanted": true },
  "quality_gate": { "wanted": true, "auto_fix": true, "reports": [] },
  "worktree": { "created": false, "path": "", "branch": "" },
  "pr": { "wanted": false, "ticket": "" },
  "watch": { "wanted": true, "auto_solve": true },
  "stack": { "wanted": false, "order": [], "refused": "" }
}
```

## Field meanings

- Set `start_sha` to the result of `git rev-parse HEAD` at run start. Use the same value for every unit.
- Leave `batch_base_sha` at `""` until the unit starts (§3.2). A dependent PR's base does not exist until its parent is ready.

- Seed `base.ref` with the Git ref chosen in §1.2 and `base.branch_override` with the exact explicit branch name, or `null` for resolver output.

  On resume, recover both choices from the original pre-flight record if the state file lacks `base`.

- Create one `tasks[]` entry per resolved task ID in the unit. Set its status to `"in_progress"` at dispatch.
  - Set `branch` for a stack layer or per-task worktree. Set `worktree_path` only for a per-task worktree.
    Copy `worktree`, `pr`, `repo_green_gate.wanted` and `quality_gate.wanted` from §1.2.
  - `quality_gate.auto_fix` is §1.2's auto-fix choice, default true, read only when `wanted` is true.

- Request `task-dependencies PLAN` from [read-plan-tasks](../../read-plan-tasks/SKILL.md) once per validated plan. Require one row per selected task and stop on parser failure.

  - Each row is `Task N<TAB>Task A,Task B`. Convert the second field to bare ids such as `["3", "5"]`, or `[]` for an empty field.
  - Set `depends_on` now. Without it, `implement-loop-state.py` selects the lowest ID first and cannot check dependencies.

  - Count an ID missing from the unit's `tasks[]` as satisfied. It belongs to an earlier PR that `pr-awareness.md` requires to be `[Done]`.

- `stack.order` is this unit's confirmed layer order (§1.2). When `stack.wanted` is true, §3.4 follows this order, overriding the script's ordering based solely on dependencies.
  - Keeps its default unless the developer explicitly asked for stacked delivery (§1.2).

- `stack.refused` names the check that forced `wanted: false` despite a request for stacked delivery (`""` if no check did), so the batch-end report can explain why.

- `pr_label` is `""` on a plain run, else the `PR-N` that file belongs to.
- §5.2/§5.4 append `attempts[]` entries as `{ "task", "n", "result", "signature", "at" }`.
- `watch.wanted` and `watch.auto_solve` store §1.2's watch choices. Both default to true. Read `auto_solve` only when `wanted` is true.
  - Use phase `watching` for the last unit's nested watch after printing the package and before writing `presented`. See `watch-after-push.md`.

- `baseline.log_path` and `baseline.failures` come from §1.6, empty when `repo_green_gate.wanted` is `false`.
- Copy §1.6's **Suite inventory** verbatim into `baseline.inventory` for comparison at §8.3. Leave it empty when `repo_green_gate.wanted` is `false`.
