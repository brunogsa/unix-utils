# Metrics Candidates

Apply the hard and soft metric rules in [metrics lens §4](metrics-lens.md#4-rule-measured-records) to the verdict's dead code and mutation sections.

Confirm each `dead_code` entry or dismiss it as a false positive. Judge each surviving mutant as an advisory result.

## Dead code candidate

- Grep the whole repo for the symbol, including string lookups, reflection, `getattr`, framework entry points and config files.
  - [Why] The tool sees only static references, so a name reached by string reads as dead.

- Delete: write one `[metrics]` finding naming the symbol, its file and line, and the grep that found no caller.

- Keep: one dismissal line (`metrics-lens.md` §6) naming the reference the tool missed.

- A pessimistic entry (tooling deferred): one finding saying the tool did not run.

## Surviving mutant

- Each entry describes a change that caused no related test to fail.

- Write one `[metrics]` finding per entry. Name the test that should fail and the missing assertion, including the expected value or effect.

- If a mutant behaves exactly like the original, explain why in one dismissal line. Write no finding for it.

- A "no related test" entry: one finding naming the test file to add.

- A pessimistic entry (the tool could not run): one finding saying the file was not mutation-tested.

## Mutants not run

- For unmeasured mutants without a per-file pessimistic entry, report them as not measured. Never call them killed or passing, and write no finding.
