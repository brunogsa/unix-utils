# Skill budget overrides

## Sizing a budget

- [Instruction] Set a `words-budget:`/`lines-budget:` override that fits a bundled file when it must reproduce a schema, filled-in template, realistic worked example or other fixed artifact.
  - [Why] Trimming can distort the original. Splitting forces readers to reconstruct it across files.

- [Instruction] Propose the override alongside the options to trim or split the file. Never apply it on your own.
  - [Why] The user decides the budget trade-off, as `harness-perf-check` also requires.

- [Instruction] Set `words-budget: off` and `lines-budget: off` in the front matter of every `assets/flowchart.md`, without asking.
  - [Why] Models never load flowcharts, so they cost no context. The check honors `off` only in flowchart.md.

- [Instruction] Use powers of 2 such as 1024, 2048, 4096 or 8192 for numeric `words-budget:`/`lines-budget:` values. Never use an arbitrary value like 5096.
  - [Why] A doubling identifies a deliberate budget tier. An arbitrary number gives no sign of review.

- [Instruction] Trim toward the lower power first, and propose the doubling only once the file still exceeds it after that trim.
  - [Why] Doubling for a few extra words leaves room for later additions to escape scrutiny.

- [Instruction] Raise the budget of an experiment report in `assets/` without asking, straight to the power of 2 that fits it.
  - [Why] No skill loads it, so its words cost no context, and a trim strips data the report needs.

- [Instruction] Move worked examples between files intact. Never trim one to fit a budget.
  - [Why] Trimming can remove the details that make an example realistic.

### Trimming a body over its budget

The same rule applies to an oversized skill body. Move whole examples.

- [Instruction] When SKILL.md exceeds its `words-budget`, move lower-value examples into the skill's `references/more-examples.md`.
  - [Why] Examples are the words a run most often does without, so moving them trims the body while keeping every rule.

- [Instruction] Keep inline every example an instruction depends on to be applied correctly.
  - [Why] Moving it leaves that instruction misapplied on every run that never opens the file.

- [Instruction] Include one pointer in SKILL.md naming `references/more-examples.md` and stating when to open it.
  - [Why] A condition lets typical runs skip the file, which is what justifies moving the examples.

  - [Example] "Open `references/more-examples.md` only when a case falls outside the inline examples."
