# Where a spec or plan lesson lands

SKILL.md step 4 loads this file when a candidate is about a spec or plan, or about the system one specifies.

- How a spec or plan is authored (acceptance-criterion shape, a required spec section, a required plan task kind) → the `spec-writer` / `plan-writer` agent, or the spec-driven-development skill

- What a spec or plan reviewer should have caught → the `spec-reviewer` / `plan-reviewer` agent or the spec-driven-development skill
  - Use `prepare-review-verdict` when a code reviewer would also miss it.

- A design principle about the system being specified → `code-standards`, or `test-standards` for test strategy
  - Examples: a closed enum over an open string, a missing identity field is an error, a data format detected at the boundary.

  - Use the global `AGENTS.md` when the principle is cross-cutting.
