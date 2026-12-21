# Outcome record: severity and unselected findings

Use these rules when recording verdict selections.

## Severity

- When the mark specifies severity (`[Important] AI!: ...`), record it with source `developer` and keep the reviewer's severity alongside it.
  - [Example] A reviewer-rated `[Nit]` finding marked `[Important] AI!: apply this if the cache is shared` records severity `Important`, source `developer`, reviewer severity `Nit`.

- When the developer gives no severity and the reviewer rated it, record the reviewer's severity with source `reviewer`.
  - [Why] The source tells a reader the rating was not the developer's call.

  - [Example] Finding `### 2. 🟡 [Recommended][correctness] Unbounded retry` marked `AI!:` with no severity records severity `Recommended`, source `reviewer`.

- When neither gave a severity, assume `Important`, `Recommended` or `Nit` from the severity definitions and record source `assumed`.
  - [Why] Readers need a severity to prioritize findings and a source to distinguish an estimate from a human rating.

  - [Example] A code-file marker `# AI!: retry once` with no severity records one of the three, source `assumed`.

- Use the caller's mapped severity for a legacy verdict.

## Unmarked and unselected findings

- For `--marked-in` and a quality-gate caller's explicit required-test list, leave unselected findings with their existing text and write no record for them.
  - Why: choosing one file or a required-test subset does not express a decision on other findings.

- Record `SKIPPED (user skipped it)` for a finding left unmarked in marked mode, or outside the developer's typed selection.

- That record is decided by `developer` and carries no evidence and no `no_evidence` flag.
  - [Why] The developer's silence is a decision needing a final record.

  - [Example] With a floor selection, a finding below the floor reads `SKIPPED (user skipped it)` even if it carries an `AI!:` mark. Only marks within the selection count.

- Write no outcome line and no record for an unmarked finding in a verdict file whose source the run did not select.

- Write no outcome line and no record for a finding headed `[Done]` that has no outcome line.
  - [Why] A record would claim a decision nobody made.
