# Outcome record: severity and unselected findings

The severity and unselected-finding rules of the outcome record whose fields are in `outcome-record.md`, in this folder.

## Severity

- When a severity rides in the mark (`[Important] AI!: ...`), record it with source `developer`, keeping the reviewer's own beside it.
  - [Example] A reviewer-rated `[Nit]` finding marked `[Important] AI!: apply this if the cache is shared` records severity `Important`, source `developer`, reviewer severity `Nit`.

- When the developer gives no severity and the reviewer rated it, record the reviewer's severity with source `reviewer`.
  - [Why] The source tells a reader the rating was not the developer's call.

  - [Example] Finding `### 2. 🟡 [Recommended][correctness] Unbounded retry` marked `AI!:` with no severity records severity `Recommended`, source `reviewer`.

- When neither gave a severity, assume `Important`, `Recommended` or `Nit` from the severity definitions and record source `assumed`.
  - [Why] An unranked record is useless, and the source keeps a guess apart from a person's rating.

  - [Example] A code-file marker `# AI!: retry once` with no severity records one of the three, source `assumed`.

- Legacy `HIGH`, `MEDIUM` and `LOW` tags and a marker severity outside the three follow "Legacy severities" in `mark-grammar.md`.

## Unmarked and unselected findings

- For `--marked-in` and a quality-gate caller's explicit required-test list, leave unselected findings with their existing text and write no record for them.
  - Why: choosing one file or a required-test subset does not express a decision on other findings.

- Record `SKIPPED (user skipped it)` for a finding left unmarked in marked mode, or outside the developer's typed selection.

- That record is decided by `developer` and carries no evidence and no `no_evidence` flag.
  - [Why] The developer's silence is a decision needing a final record.

  - [Example] Under a floor selection a finding below the floor reads `SKIPPED (user skipped it)` even when it carries an `AI!:` mark - the mark does not count outside the selection.

- Write no outcome line and no record for an unmarked finding in a verdict file whose source the run did not select.

- Write no outcome line and no record for a finding headed `[Done]` that has no outcome line.
  - [Why] A record would claim a decision nobody made.
