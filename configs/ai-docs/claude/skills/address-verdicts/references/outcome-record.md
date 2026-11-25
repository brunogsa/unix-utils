# Outcome record

`address-verdicts`, `address-pr-comments`, `address-ai-comments`, quality-gate's fix judge and the code-reviewer tail write the same outcome record. Each one points here and never restates it. The marks and outcome lines it records are in `mark-grammar.md`, and the reopen and failure rules are in `outcome-reopening-and-failures.md`, both in this folder.

Each address skill builds one self-contained record per finding once the finding's outcome is final. It pipes that record as one JSON object on stdin to `~/.claude/scripts/append-learning-record.py --stamp <the finding's commit stamp>`, which adds `commit_stamp`, `frozen_code`, `repo`, `branch` and `cwd` and appends it to the gitignored learning queue. Field names are snake_case and every time is UTC ISO-8601 ending in `Z`, such as `2026-11-22T14:03:00Z`.

| Field | Holds |
|---|---|
| `finding_id` | The finding's identity, the same on every record of that finding |
| `outcome` | `APPLIED`, `SKIPPED` or `INVALID` |
| `sha` | The fix commit, for `APPLIED` |
| `reason` | The reason for `SKIPPED`, or the why for `INVALID` |
| `evidence` | The `path:line`, command output or doc link under the outcome line |
| `raised_by` | The AI review skill by name, a teammate's GitHub login, or `developer`; a human raiser names no AI review skill |
| `written_by` | The name of the skill that wrote the record, such as `quality-gate` or `address-verdicts` |
| `supersedes` | The `finding_id` and `captured_at` of the earlier record this one replaces, kept even after the learning step consumed it or its day file was deleted |
| `overruled` | The judge's earlier `SKIPPED` or `INVALID` ruling, with its reason, when the developer reopened it |
| `no_evidence` | `true` when an `INVALID`, or a `SKIPPED` the AI judge wrote, has no evidence below it |
| `decided_by` | `developer` or `ai_judge` |
| `severity` | The severity at outcome time |
| `severity_source` | `developer`, `reviewer` or `assumed` |
| `reviewer_severity` | The reviewer's severity, kept beside a developer-given one |
| `developer_note` | The text after the mark, when one exists |
| `pr` | The branch's PR; with no PR yet, `repo` and `branch` instead |
| `captured_at` | When the record is written, UTC `Z` |
| `session_id` | The id of the Claude Code session that wrote the record |

- Omit a skill-built field that does not apply - never write an empty placeholder.
  - [Why] A reader of the queue cannot tell an absent sha from a lost one when both are blank.

- The script's git fields (`commit_stamp`, `frozen_code`, `repo`, `branch`, `cwd`) are always written, `null` when git cannot supply them.
  - [Why] A null states "git could not say", so a reader never mistakes a missing key for a skipped one.

## Append failures

- On exit 1 (failed queue write), warn naming every finding whose append failed, listed together in the run's report, and do not fail the run.
  - [Why] The finding's fix and reply are already done, so only the learning record is lost and the warning keeps that visible.

- Still apply the finding and post its reply after a failed append.
  - [Why] The developer's fix must not wait on the learning queue.

- Leave an `address-ai-comments` code-file marker unstripped after a failed append.
  - [Why] The strip comes only after the record exists (`../../address-ai-comments/references/marker-lifecycle.md`, "Order of writes"), so the next run still finds the marker.

- On exit 2 (bad input), report an input error naming the finding in the run's final report, not a queue failure.
  - [Why] Exit 2 means the skill built a bad record, and retrying the queue write cannot fix it.

- Never append a second record, or re-handle the finding, for a finding that already has an outcome line, even after the store deleted its day file.
  - [Why] The outcome line is the proof the finding was handled, and a deleted day file does not undo that.

- Except the one missing record for a finding whose code-file marker is still in its file: write that record once, strip the marker, and apply nothing.
  - [Why] A marker still in its file means the first append failed, so only the record is missing.

## Severity

- When a `[Important] AI!: ...` style severity rides in the mark, the record carries that severity with source `developer`, and keeps the reviewer's own severity beside it.
  - [Example] A reviewer-rated `[Nit]` finding marked `[Important] AI!: apply this if the cache is shared` records severity `Important`, source `developer`, reviewer severity `Nit`.

- When the developer gives no severity and the reviewer rated the finding, the record carries the reviewer's severity with source `reviewer`.
  - [Why] The reviewer's rating is the best severity on hand, and the source tells a reader it was not the developer's call.

  - [Example] Finding `### 2. [Recommended][correctness] Unbounded retry` marked `AI!:` with no severity records severity `Recommended`, source `reviewer`.

- When neither the developer nor the reviewer gave a severity, assume one of `Important`, `Recommended` or `Nit` from the severity definitions and record source `assumed`.
  - [Why] A record with no severity cannot be ranked, and the source keeps a guess apart from a rating a person made.

  - [Example] A code-file marker `# AI!: retry once` with no severity records one of the three, source `assumed`.

- Legacy `HIGH`, `MEDIUM` and `LOW` tags and a marker severity outside the three follow "Legacy severities" in `mark-grammar.md`.

## Unmarked and unselected findings

- Record `SKIPPED (user skipped it)` for a finding left unmarked in marked mode, or outside the developer's typed selection.

- That record is decided by `developer` and carries no evidence and no `no_evidence` flag.
  - [Why] The developer's silence is a decision, and it needs a final record like any other.

  - [Example] Under a floor selection a finding below the floor reads `SKIPPED (user skipped it)` even when it carries an `AI!:` mark - the mark does not count outside the selection.

- Write no outcome line and no record for an unmarked finding in a verdict file whose source the run did not select.

- Write no outcome line and no record for a finding headed `[Done]` that has no outcome line.
  - [Why] Such a finding is still open or already closed, so a record would claim a decision nobody made.

## One final record per finding

Every run ends with exactly one final record per finding, or the finding appears in one of these three lists of the run report:

- Failed to apply, pending retry.
- A failed record write, named in the run's warning so it is never silently missing.
- Held for the developer, with its evidence.
