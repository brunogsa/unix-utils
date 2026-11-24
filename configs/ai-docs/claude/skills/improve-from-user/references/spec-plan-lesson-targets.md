# Where a spec or plan lesson lands

SKILL.md step 4 loads this file when a candidate is about a spec or plan, or about the system one specifies.

- How a spec or plan is authored (acceptance-criterion shape, a required spec section, a required plan task kind) → the `spec-writer` / `plan-writer` agent, or `skills/spec-driven-development/references/`
  - Those files are `spec-writing.md`, `spec-acceptance-criteria.md`, `plan-writing.md`, `plan-tasks-and-appendix.md`, `plan-task-details-and-decisions.md`, `self-review-checks.md`.

- What a spec or plan reviewer should have caught → the `spec-reviewer` / `plan-reviewer` agent or `self-review-checks.md`
  - Use `code-review-pipeline/references/review-principles.md` when a code reviewer would also miss it.

- A design principle about the system being specified → `code-standards`, or `test-standards` for test strategy
  - Examples: a closed enum over an open string, a missing identity field is an error, a data format detected at the boundary.

  - Use the global `CLAUDE.md` when the principle is cross-cutting.
