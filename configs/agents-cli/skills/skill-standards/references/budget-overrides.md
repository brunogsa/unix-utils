# Skill budget overrides

## Sizing a budget

- [Instruction] If a bundled file must reproduce a schema, filled-in template, realistic worked example or other fixed material, set a `words-budget:`/`lines-budget:` override large enough to keep it intact.
  - [Why] Trimming can distort the original. Splitting forces readers to reconstruct it across files.

- [Instruction] Propose the override alongside the options to trim or split the file. Never apply it on your own.
  - [Why] The user decides the budget trade-off, as `harness-perf-check` also requires.

- [Instruction] Set `words-budget: off` and `lines-budget: off` in the front matter of every `assets/flowchart.md`, without asking.
  - [Why] Models never load flowcharts, so they cost no context. The check honors `off` only in flowchart.md.

- [Instruction] Use powers of 2 such as 1024, 2048, 4096 or 8192 for numeric `words-budget:`/`lines-budget:` values. Never use an arbitrary value like 5096.
  - [Why] Doubling shows you chose a budget deliberately. An arbitrary number gives no sign of review.

- [Instruction] First try to fit the file within the lower power of 2. Propose doubling the budget only if the trimmed file still exceeds it.
  - [Why] Doubling for a few extra words lets later additions go unchecked.

- [Instruction] For an experiment report in `assets/`, raise the budget directly to the power of 2 that fits it without asking.
  - [Why] No skill loads the report, so trimming it saves no context and removes data the report needs.

- [Instruction] Move worked examples between files intact. Never trim one to fit a budget.
  - [Why] Trimming can remove the details that make an example realistic.

### Trimming a body over its budget

The same rule applies to an oversized skill body. Move whole examples.

- [Instruction] When SKILL.md exceeds its `words-budget`, move lower-value examples into the skill's `references/more-examples.md`.
  - [Why] Runs can often skip examples. Moving them shortens the file while keeping every rule.

- [Instruction] Keep each example with its instruction if readers need it to follow the rule correctly.
  - [Why] Runs that skip the separate file would otherwise apply the rule incorrectly.

- [Instruction] Include one pointer in SKILL.md naming `references/more-examples.md` and stating when to open it.
  - [Why] A condition lets typical runs skip the file, which is what justifies moving the examples.

  - [Example] "Open `references/more-examples.md` only when a case falls outside the inline examples."
