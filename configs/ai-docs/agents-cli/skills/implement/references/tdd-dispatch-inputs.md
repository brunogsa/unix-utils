
### 4.1. Context contract - tdd-green-coder lane

Push a `Context`/`Units`/`Verification`/`Optional` block verbatim, using `tdd-green-coder.md`'s Inputs field names; the subagent pulls nothing from CWD.

Build one block per layer, scoped to that layer's units, from the plan's per-task layer grouping (innermost layer first; a task with no grouping is one layer). Push that block to each of the chain's three steps - `tdd-test-writer`, `tdd-red-verifier`, then `tdd-green-coder` - with the same `<run-label>` suffixed `-layer<i>`.

Read Units, Verification, and Files from the task's `### N.` entry under the appendix `## Task Breakdown`, and its planned-test titles from the criterion entries' Automated tests leaves tagged `// T<N>`.

- **Context**: the task's heading and brief description, plan's own words.
- **Units**: the task's acceptance criteria and planned-test titles, one unit per forcing case, in the plan slice's order.
  - Cap one dispatch at **3 units**; a bigger task splits into ≤3-unit dispatches, each its own `<run-label>`. `tdd-green-coder.md` forbids self-splitting; enforce it here.
  - Even a single-unit dispatch has auto-compacted before, so keep the pushed prompt small.
  - Chunks of one task run **sequentially**, never in parallel - same branch, same git index. Cross-task parallelism stays with `run-tasks-in-worktrees` (§5.4).
  - Give a later chunk's **Context** a one-line summary of earlier chunks' landing, plus `base:`, so it can `git log` the *why*.
  - A test and the change it covers are **one unit, never two**: `tdd-green-coder` commits one per unit; splitting them violates commit-standards.

- **Verification**: the task's **task-scoped verification commands only**, when the plan names any.
  - Strip any repo-wide/full-suite command (e.g. `test:agentic`, `yarn lint`) before pushing - a subagent verifies only its own change.
  - A stripped requirement isn't dropped: §8.3's gate re-covers it when on; §8.4's package names it when off.
  - When the plan names none, **omit the field**; `tdd-green-coder.md` derives one, and [`derived-verification.md`](derived-verification.md) says how to check it.

- **Optional**:
  - `files:` - the task's **Files (logical order)** list as the **starting set** - touch more when needed, per §4.3.
  - `references:` - `plan_<slug>.md`, plus `spec_<slug>.md` when one exists.
  - `base:` - `BATCH_BASE_SHA` and the base branch.
  - `worktree:` - left unset: a single-worktree run sits inside that worktree via CWD (§1.4); a per-task worktree routes through `run-tasks-in-worktrees`'s four-input contract (§5.4).
  - `<run-label>` - this task's number.

Everything else is baked into `tdd-green-coder.md`. Don't re-push any of it.
