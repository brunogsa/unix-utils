# Where a spec or plan lesson lands

In step 4 of SKILL.md, read this file for lessons about a spec, a plan or the system it describes.

- Route writing lessons to the matching writer. Put shared structure in the [spec](../../../formats/spec/FORMAT.md), [plan](../../../formats/plan/FORMAT.md) or [criteria](../../../formats/tac.md) format.

- For an issue a spec or plan reviewer should have caught, use `spec-reviewer`, `plan-reviewer` or `check-spec-and-plan`.
  - Use [write-review-report](../../../internal-skills/write-review-report/SKILL.md) when a code reviewer would also miss it.

- Put system design principles in `code-standards` and test strategy in `test-standards`.
  - Examples include choosing a closed enum over an open string, treating a missing identity field as an error and detecting a data format at the boundary.

  - Use the global `AGENTS.md` when the principle applies across areas.
