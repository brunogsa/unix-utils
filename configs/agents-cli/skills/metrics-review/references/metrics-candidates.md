# Metrics Candidates

Apply the hard and soft metric rules in [metrics lens §4](metrics-lens.md#4-rule-measured-records) to the verdict's dead code and mutation sections.

Confirm each `dead_code` entry or dismiss it as a false positive. Treat each surviving mutant, a deliberate code change that tests missed, as an advisory result.

## Dead code candidate

- Grep the whole repo for the symbol, including string lookups, reflection, `getattr`, framework entry points and config files.
  - [Why] The tool sees only static references, so it can miss a caller that looks up a name by string.

- If no caller exists, write one `[metrics]` finding naming the symbol, its file and line, and the grep that found no caller.

- If you find a caller, dismiss the entry in one line (`metrics-lens.md` §6). Name the reference the tool missed.

- If the tool was deferred, the entry assumes failure. Write one finding saying the tool did not run.

## Surviving mutant

- Each entry describes a change that caused no related test to fail.

- Write one `[metrics]` finding per entry. Name the test that should fail and the missing assertion, including the expected value or effect.

- If a mutant behaves exactly like the original, explain why in one dismissal line. Write no finding for it.

- For a "no related test" entry, write one finding naming the test file to add.

- If the tool could not run, the entry assumes failure. Write one finding saying the file was not mutation-tested.

## Mutants not run

- Report unmeasured mutants as such unless the file has an entry that assumes failure. Never call them killed or passing, and write no finding.
