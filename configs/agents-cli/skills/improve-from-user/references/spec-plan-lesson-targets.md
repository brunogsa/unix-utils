# Where a spec or plan lesson lands

SKILL.md step 4 loads this file when a candidate is about a spec or plan, or about the system one specifies.

- Spec and plan authoring lessons go to the matching writer agent or authoring standard: `spec-standards` for acceptance criteria and spec sections, `plan-standards` for tasks and plan structure.

- For an issue a spec or plan reviewer should have caught, use `spec-reviewer`, `plan-reviewer` or `check-spec-and-plan`.
  - Use `write-review-verdict` when a code reviewer would also miss it.

- Put system design principles in `code-standards` and test strategy in `test-standards`.
  - Examples include choosing a closed enum over an open string, treating a missing identity field as an error and detecting a data format at the boundary.

  - Use the global `AGENTS.md` when the principle is cross-cutting.
