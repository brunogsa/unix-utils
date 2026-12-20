# Metrics Candidates

Rules for the verdict's dead code and mutation sections. Whether a metric blocks or is judged follows the hard/soft split in [metrics lens §4](metrics-lens.md#4-rule-measured-records): a `dead_code` entry is confirmed or dismissed as a false positive, while a surviving mutant is advisory and you rule it.

## Dead code candidate

- Grep the whole repo for the symbol, including string lookups, reflection, `getattr`, framework entry points and config files.
  - [Why] The tool sees only static references, so a name reached by string reads as dead.

- Delete: write one `[metrics]` finding naming the symbol, its file and line, and the grep that found no caller.

- Keep: one dismissal line (`metrics-lens.md` §6) naming the reference the tool missed.

- A pessimistic entry (tooling deferred): one finding saying the tool did not run.

## Surviving mutant

- Each entry is a change no related test failed on.

- Write one `[metrics]` finding per entry naming the test that should fail and the assertion it lacks: the expected value or effect.

- An equivalent mutant, one that behaves exactly like the original, gets one dismissal line saying why, no finding.

- A "no related test" entry: one finding naming the test file to add.

- A pessimistic entry (the tool could not run): one finding saying the file was not mutation-tested.

## Mutants not run

- For unmeasured mutants without a per-file pessimistic entry, report them as not measured. Never call them killed or passing, and write no finding.
