# Skill authoring examples

## Client differences

- A skill states the shared rules, then points to `references/codex.md` for CLI commands and `references/claude-code.md` for Task tool calls.

## Names and side effects

- `read-plan-tasks` returns tasks from a plan. `doc-sections-standards` supplies a reference convention.

- `measure-code-changes` measures a diff. `record-learning` records what humans decided about review findings.

- A PR watcher that can push fixes names that effect in its description.

## Public entry points

- Invoke `doc-sections-standards` by name or link to its root `SKILL.md`. That skill chooses its own files and steps.

## Links and optional reading

- Link to a worked example from the relevant step. Link the diagrams from that example. Mark background reading and human-only material as optional.

- Some runs skip a reference. Only a subagent reads its own instructions. Long workflows load later steps after compaction.

## Splitting files and naming sections

- In `wave5-emit.md`, each run needed either `## github mode` or `## local mode`. Splitting it into `wave5-emit-github.md` and `wave5-emit-local.md` lets each run skip one.

- Readers always use all twelve principles in `review-principles.md`, at ~100 words each. Trimming keeps them together.

- Bad: `batch-end-2.md`, "steps 4-7 live elsewhere". Good: `batch-end-review.md`, "the repo-green gate, quality-gate tail, package, and finalize steps".

## Delegation and completion criteria

- Give `dispatch-and-verify-agents` a clearly defined task and use the result it returns.

- Replace "produce a review" with "list every modified function and its test, or mark the function untested."
