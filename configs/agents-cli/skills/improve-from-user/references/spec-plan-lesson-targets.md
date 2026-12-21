# Where a spec or plan lesson lands

In step 4 of SKILL.md, read this file for lessons about a spec, a plan or the system it describes.

- Put writing lessons in the matching writer agent or standard. Use `spec-standards` for acceptance criteria and spec sections, `plan-standards` for tasks and plan structure.

- For an issue a spec or plan reviewer should have caught, use `spec-reviewer`, `plan-reviewer` or `check-spec-and-plan`.
  - Use `write-review-verdict` when a code reviewer would also miss it.

- Put system design principles in `code-standards` and test strategy in `test-standards`.
  - Examples include choosing a closed enum over an open string, treating a missing identity field as an error and detecting a data format at the boundary.

  - Use the global `AGENTS.md` when the principle applies across areas.
