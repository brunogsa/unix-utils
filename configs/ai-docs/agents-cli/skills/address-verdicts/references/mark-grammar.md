# Verdict selection and reopening

Use [parse-ai-markers](../../parse-ai-markers/SKILL.md) for syntax and [record-finding-outcome](../../record-finding-outcome/SKILL.md) to resolve decisions before writing. A failed apply or judge follows [outcome reopening and failures](outcome-reopening-and-failures.md). With `--auto`, the judge answers questions without waiting for the developer.

## Legacy severities

- Read a legacy `HIGH`, `MEDIUM` or `LOW` as `Important`, `Recommended` or `Nit` through 2026-12-31 UTC, and record the mapped severity with source `reviewer`.
  - [Why] Legacy tags still appear in active verdicts, so rejecting them breaks ongoing work.

  - [Example] `### 1. [HIGH][correctness] ...` applied at `2026-12-31T23:00:00Z` records severity `Important`, source `reviewer`.

- From 2027-01-01 UTC a legacy tag counts as no severity, so the record carries an assumed one with source `assumed`.
  - [Why] After the cut-off only the current tags are a reviewer's rating.

- Assume a severity, source `assumed`, for a marker severity that is not `Important`, `Recommended` or `Nit`, and list the marker and its severity in the run's warning.
  - [Why] A silent guess hides that the developer's tag was not understood.

  - [Example] `# [Critical] AI!: retry once` records one of the three, source `assumed`, and the warning names the marker and `[Critical]`.

## Marks that are not acted on

- Select no finding that has an outcome line and no mark written since: dispatch nothing and write no record.
  - [Why] Its outcome is already final, so a second run would write a second record for one decision.

  - [Example] A finding with `INVALID (<why>)` and no new mark stays out of `/address-verdicts all`.

- When a finding with an outcome line still has its code-file marker in its file, write the outcome's missing record, strip the marker, and apply nothing.
  - [Why] The outcome is already final, so applying again would write a second record for one decision.

- Keep a legacy tag beside an `INVALID (` line out of the run, write no record, and list it in the run's warning.
  - [Why] The tag and the ruling disagree, and only the developer can say which one stands.
