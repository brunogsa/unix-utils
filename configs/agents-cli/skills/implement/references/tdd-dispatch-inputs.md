
### 4.1. Context contract - tdd-green-coder lane

Supply a `Context`/`Units`/`Verification`/`Optional` block verbatim using the Inputs field names from `tdd-green-coder.md`. The subagent reads no inputs from CWD.

Build one block per layer using only that layer's units. Follow the plan's task grouping, innermost layer first. Treat an ungrouped task as one layer.
Send the same block and `<run-label>` suffixed `-layer<i>` to `tdd-test-writer`, `tdd-red-verifier`, then `tdd-green-coder`.

Read Units, Verification, and Files from the task's `### N.` entry under the appendix `## Task Breakdown`, and its planned-test titles from the criterion entries' Automated tests leaves tagged `// T<N>`.

- **Context**: the task's heading and brief description, plan's own words.
- **Units**: the task's acceptance criteria and planned-test titles, one unit for each case that requires an implementation change, in the order given for that part of the plan.
  - Limit each dispatch to **3 units**. Split larger tasks into chunks of at most 3 units with distinct `<run-label>` values. `tdd-green-coder.md` forbids the coder from splitting its own task.
  - Keep prompts short. Even a single-unit dispatch has triggered automatic compaction.
  - Run chunks of one task sequentially because they share a branch and Git index. Keep that task's assignment across all three dispatches.
  - In each later chunk's **Context**, summarize previous commits in one line and include `base:` so the coder can read the rationale with `git log`.
  - Count a test and its change as **one unit**. Commit the test in RED and the change in GREEN.

- **Verification**: the task's **task-scoped verification commands only**, when the plan names any.
  - Remove repo-wide and full-suite commands such as `test:agentic` and `yarn lint` before dispatch. A subagent verifies only its own change.
  - The §8.3 gate checks removed requirements when enabled. Otherwise, list them in §8.4's package.
  - If the plan names no task-scoped commands, **omit the field**. `tdd-green-coder.md` derives a command. Check it per [`derived-verification.md`](derived-verification.md).

- **Optional**:
  - `files:` - the task's **Files (logical order)** list as the **starting set** - touch more when needed, per §4.3.
  - `references:` - `plan_<slug>.md`, plus `spec_<slug>.md` when one exists.
  - `base:` - `BATCH_BASE_SHA` and the base branch.
  - `worktree:` gives the verified task path and branch, even for one task. Start each agent there. Never ask a worker to create a checkout.
  - For detached metrics, pass `helper-slot:` with the reserved run, item and slot. Give the independent GREEN verifier a reserved slot through [git-worktrees](../../git-worktrees/SKILL.md) too. Reuse only verified vacant slots.

  - `<run-label>` - this task's number.

Leave all other instructions in `tdd-green-coder.md`. Never repeat them in the prompt.
