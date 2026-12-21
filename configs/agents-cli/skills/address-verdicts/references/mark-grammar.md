# Verdict selection and reopening

Use [parse-ai-markers](../../parse-ai-markers/SKILL.md) for syntax and [record-learning](../../record-learning/SKILL.md) to resolve decisions before writing.

If a fix or the judge fails, follow [outcome reopening and failures](outcome-reopening-and-failures.md).
With `--auto`, the judge answers questions without waiting for the developer.

## Legacy severities

- Read a legacy `HIGH`, `MEDIUM` or `LOW` as `Important`, `Recommended` or `Nit` through 2026-12-31 UTC, and record the mapped severity with source `reviewer`.
  - [Why] Legacy tags still appear in active verdicts, so rejecting them breaks ongoing work.

  - [Example] `### 1. [HIGH][correctness] ...` applied at `2026-12-31T23:00:00Z` records severity `Important`, source `reviewer`.

- From 2027-01-01 UTC, treat a legacy tag as missing severity. Choose a severity and record its source as `assumed`.
  - [Why] After the cut-off only the current tags are a reviewer's rating.

- Choose a severity with source `assumed` when a marker's severity falls outside `Important`, `Recommended` and `Nit`. List the marker and its severity in the run's warning.
  - [Why] A silent guess hides that the developer's tag was not understood.

  - [Example] `# [Critical] AI!: retry once` records one of the three, source `assumed`, and the warning names the marker and `[Critical]`.

## Marks that are not acted on

- Exclude any finding that has an outcome line and no newer mark. Assign no work and write no record.
  - [Why] Its outcome is already final, so a second run would write a second record for one decision.

  - [Example] A finding with `INVALID (<why>)` and no new mark stays out of `/address-verdicts all`.

- If a finding has an outcome line but the marker remains in the code file, write the missing record, remove the marker and apply nothing.
  - [Why] The outcome is already final, so applying again would write a second record for one decision.

- Keep a legacy tag beside an `INVALID (` line out of the run, write no record, and list it in the run's warning.
  - [Why] The tag and the ruling disagree, and only the developer can say which one stands.
