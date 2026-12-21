# Outcome record

Use [parse-ai-markers](../../parse-ai-markers/SKILL.md) to interpret the developer's mark.

Once the outcome is final, pipe each self-contained JSON object on stdin to `~/unix-utils/configs/agents-cli/scripts/append-learning-record.py --stamp <the finding's commit stamp>`.

The script appends to the gitignored learning queue. Use the [learning record format](../../../formats/learning-record.md) for fields, authorship and thread identity. Preserve the caller’s severity and its source.

Use the applying skill’s name for `written_by` and the original review skill’s name for an AI `raised_by`. For Codex, read `session_id` from the rollout’s `session_meta`.

Only [address-pr-comments](../../address-pr-comments/SKILL.md) supplies `proof_key`. Leave `learning_outcome` to [improve-from-user](../../improve-from-user/SKILL.md), which skips decided lessons.

For [rejected values](../../../formats/learning-record.md#rejected-values), the script names the field on stderr and exits 2 without appending anything.

Keep an acted-on instruction in the verdict outcome where applicable. The applying skill writes the final record. Report failed appends and keep the marker for retry.

## One final record per finding

Write one final record per selected finding that requires one. For grouped PR comments, write one per [source thread](../../../formats/learning-record.md#pr-thread-identity).

When a required record is missing, include the finding in one of the three lists in the run report.

- Failed to apply, pending retry.
- Record write failed. Name the failure in the run warning.
- Held for the developer, with its evidence.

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

- For `--marked-in` and an explicit list of required tests from quality-gate, leave unselected findings unchanged and write no record for them.
  - Choosing one file or some required tests leaves the other findings undecided.

- Record `SKIPPED (user skipped it)` for a finding left unmarked in marked mode, or outside the developer's typed selection.

- Credit that decision to `developer`. Omit both the evidence and the `no_evidence` flag.
  - [Why] The developer's silence is a decision needing a final record.

  - [Example] If the developer selects a minimum severity, a finding below it reads `SKIPPED (user skipped it)` even with an `AI!:` mark. Only marks within the selection count.

- Write no outcome line and no record for an unmarked finding in a verdict file whose source the run did not select.

- Write no outcome line and no record for a finding headed `[Done]` that has no outcome line.
  - [Why] A record would claim a decision nobody made.
