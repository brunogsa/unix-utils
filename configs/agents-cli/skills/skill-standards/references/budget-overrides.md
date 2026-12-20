# Skill budget overrides

## Sizing a budget

- [Instruction] Set an honest `words-budget:`/`lines-budget:` override on a bundled file whose size is fixed by an artifact it reproduces - a schema, a filled-in template, a realistic worked example.
  - [Why] Tightening can't shrink a faithful reproduction - a trim makes it wrong, a split scatters one thing apart.

- [Instruction] Propose that override to the user alongside the trim and split alternatives - never apply one on your own initiative.
  - [Why] The budget trade-off is the user's to own, per the same user-only rule `harness-perf-check` sets.

- [Instruction] Set `words-budget: off` and `lines-budget: off` in the front matter of every `assets/flowchart.md`, without asking.
  - [Why] The model never loads a flowchart, so its size costs no context; the check honors `off` only in flowchart.md.

- [Instruction] Set every numeric `words-budget:`/`lines-budget:` value to a power of 2 - 1024, 2048, 4096, 8192 - never a bespoke number like 5096.
  - [Why] A round doubling reads as a deliberate tier; a bespoke number reads as an unaudited guess.

- [Instruction] Trim toward the lower power first, and propose the doubling only once the file still exceeds it after that trim.
  - [Why] Doubling on a small overage buys 2x the budget for a few words, and the slack absorbs later additions unmeasured.

- [Instruction] Raise the budget of an experiment report in `assets/` without asking, straight to the power of 2 that fits it.
  - [Why] No skill loads it, so its words cost no context, and a trim strips data the report needs.

- [Instruction] Move a worked example between files intact - never trim one to fit a budget.
  - [Why] An example earns its keep by being realistic, and realism is the first thing a size-driven trim takes away.

### Trimming a body over its budget

This specializes the intact-move rule above: examples are what moves, and each still moves whole.

- [Instruction] Move the lower-value examples of a SKILL.md body over its `words-budget` into that skill's `references/more-examples.md`.
  - [Why] Examples are the words a run most often does without, so moving them trims the body while keeping every rule.

- [Instruction] Keep inline every example an instruction depends on to be applied correctly.
  - [Why] Moving it leaves that instruction misapplied on every run that never opens the file.

- [Instruction] Carry one pointer in SKILL.md naming `references/more-examples.md` and the condition under which to open it.
  - [Why] That condition is the conditional read the earn-the-move rule requires, so a typical run never loads the file.

  - [Example] "Open `references/more-examples.md` only when a case falls outside the inline examples."
