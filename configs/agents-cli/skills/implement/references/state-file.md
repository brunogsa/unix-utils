# State-file schema

Read when SKILL.md §2.3 creates the per-unit JSON state file, and whenever a script or hook field needs its meaning.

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

- `start_sha` is `git rev-parse HEAD`, identical in every unit's file - the run's anchor.
- `batch_base_sha` stays `""` until that unit starts (§3.2) - a dependent PR branches off its parent, so its base doesn't exist yet.

- Seed `base.ref` with the Git ref chosen in §1.2 and `base.branch_override` with the exact explicit branch name, or `null` for resolver output.

  On resume, recover both choices from the original pre-flight record if the state file lacks `base`.

- One `tasks[]` entry per task-id that unit resolved, flipped to `"in_progress"` at dispatch.
  - `branch` is set for a stack layer or per-task worktree. Set `worktree_path` only for a per-task worktree; `worktree`, `pr`, `repo_green_gate.wanted`, and `quality_gate.wanted` come from §1.2's chosen values.
  - `quality_gate.auto_fix` is §1.2's auto-fix choice, default true, read only when `wanted` is true.

- Request `task-dependencies PLAN` from [read-plan-tasks](../../read-plan-tasks/SKILL.md) once per validated plan. Require one row per selected task and stop on parser failure.

  - Each row is `Task N<TAB>Task A,Task B`. Convert the second field to bare ids such as `["3", "5"]`, or `[]` for an empty field.
  - `implement-loop-state.py` reads it to pick a DAG-eligible next task; unset, it degrades to lowest-id-first - seed it here.

  - An id absent from this unit's `tasks[]` counts as satisfied: it belongs to an earlier PR that `pr-awareness.md`'s stop predicate requires `[Done]`.

- `stack.order` is this unit's confirmed layer order (§1.2), which §3.4 advances through when `stack.wanted` is true, overriding the script's DAG-only ordering.
  - Keeps its default unless the developer explicitly asked for stacked delivery (§1.2).

- `stack.refused` names the gate that forced `wanted: false` against a stacked request (`""` if none did), so batch-end can explain why.

- `pr_label` is `""` on a plain run, else the `PR-N` that file belongs to.
- §5.2/§5.4 append `attempts[]` entries as `{ "task", "n", "result", "signature", "at" }`.
- `watch.wanted` and `watch.auto_solve` are §1.2's two watch answers, both default true; `auto_solve` is read only when `wanted` is true.
  - Phase `watching` is set on the run's last unit while the nested watch runs, between the package print and the `presented` write; `watch-after-push.md` owns it.

- `baseline.log_path` and `baseline.failures` come from §1.6, empty when `repo_green_gate.wanted` is `false`.
- `baseline.inventory` is the repo-green runner's **Suite inventory** from §1.6, recorded as returned, so §8.3's gate can diff its own inventory against it; empty when `repo_green_gate.wanted` is `false`.
