
### 4.1. Context contract - tdd-green-coder lane

Supply a `Context`/`Units`/`Verification`/`Optional` block verbatim using the Inputs field names from `tdd-green-coder.md`. The subagent reads no inputs from CWD.

Build one block for the entire task. Give the coordinator every planned case, including cases in different components. Keep the same attempt, [task label](../../test-driven-development/SKILL.md) and planned cases across roles.

Read Units, Verification, and Files from the task's `### N.` entry under the appendix `## Task Breakdown`, and its planned-test titles from the criterion entries' Automated tests leaves tagged `// T<N>`.

- **Context**: the task's heading and brief description, plan's own words.
- **Units**: the task's acceptance criteria and planned-test titles, grouped by behavior in plan order.
  - Keep each case and its expected result together. Include all cases in one cycle, regardless of count.
  - On repair, name the affected cases and preserve earlier evidence. Follow [TDD dispatch](../../test-driven-development/SKILL.md) for fresh proof on the repaired code.

- **Verification**: the task's **task-scoped verification commands only**, when the plan names any.
  - Remove repo-wide and full-suite commands such as `test:agentic` and `yarn lint` before dispatch. A subagent verifies only its own change.
  - The §8.3 gate checks removed requirements when enabled. Otherwise, list them in §8.4's package.
  - If none remain, omit Verification only for the writer. [Check the derived command and source](derived-verification.md).
  - Follow [TDD case selection](../../test-driven-development/SKILL.md) for permanent tests. Give RED all assigned IDs and GREEN all accepted IDs with the verified command and source.

- **Optional**:
  - `files:` - the task's **Files (logical order)** list as the **starting set** - touch more when needed, per §4.3.
  - `references:` - `plan_<slug>.md`, plus `spec_<slug>.md` when one exists.
  - `base:` - `BATCH_BASE_SHA` and the base branch.
  - `worktree:` gives the verified task path and branch, even for one task. Start all three specialists in that same checkout. Never ask a worker to create one.
  - For detached metrics, pass `helper-slot:` with the run, item and slot reserved through [git-worktrees](../../git-worktrees/SKILL.md). Verify the slot is vacant before reuse.

Leave all other instructions in `tdd-green-coder.md`. Never repeat them in the prompt.
