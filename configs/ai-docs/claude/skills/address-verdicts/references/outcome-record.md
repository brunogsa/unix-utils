# Outcome record

`address-verdicts`, `address-pr-comments`, `address-ai-comments`, quality-gate's fix judge and the code-reviewer tail write the same outcome record. Each points here and never restates it. Marks and outcome lines are in `mark-grammar.md`; reopen and failure rules are in `outcome-reopening-and-failures.md`, both in this folder.

Each address skill builds one self-contained record per finding once its outcome is final, and pipes it as one JSON object on stdin to `~/.claude/scripts/append-learning-record.py --stamp <the finding's commit stamp>`, which adds `commit_stamp`, `frozen_code`, `repo`, `branch` and `cwd` and appends it to the gitignored learning queue. Fields are snake_case and every time is UTC ISO-8601 ending in `Z`, such as `2026-11-22T14:03:00Z`.

| Field | Holds |
|---|---|
| `finding_id` | The finding's identity, the same on every record of that finding |
| `outcome` | `APPLIED`, `SKIPPED` or `INVALID` |
| `sha` | The fix commit, for `APPLIED` |
| `reason` | The reason for `SKIPPED`, or the why for `INVALID` |
| `evidence` | The `path:line`, command output or doc link under the outcome line |
| `raised_by` | The AI review skill by name, a teammate's GitHub login, or `developer`; never an AI skill for a human raiser |
| `written_by` | The name of the skill that wrote the record, such as `quality-gate` or `address-verdicts` |
| `supersedes` | The `finding_id` and `captured_at` of the earlier record this one replaces, kept after that record is consumed or deleted |
| `overruled` | The judge's earlier `SKIPPED` or `INVALID` ruling, with its reason, when the developer reopened it |
| `no_evidence` | `true` when an `INVALID`, or a `SKIPPED` the AI judge wrote, has no evidence below it |
| `decided_by` | `developer` or `ai_judge` |
| `severity` | The severity at outcome time |
| `severity_source` | `developer`, `reviewer` or `assumed` |
| `reviewer_severity` | The reviewer's severity, kept beside a developer-given one |
| `developer_note` | The text after the mark, when one exists |
| `pr` | The branch's PR; omitted when the branch has no PR yet, since the script adds `repo` and `branch` and rejects a record that sets them |
| `captured_at` | When the record is written, UTC `Z` |
| `session_id` | The id of the Claude Code or Codex session that wrote the record; a Codex id is the rollout's `session_meta` id |
| `learning_outcome` | Optional. The developer's decision on the learning, as non-empty text in the shapes `skills/improve-from-user/references/learn-ledger.md` step 5 lists, such as `change landed` |
| `landed_at` | Optional. When the fix landed, a UTC time ending in `Z`; written on a later record (the landing record), never on the first one |
| `pre_existing` | Optional. Only `true`, when the defect was already there before this change; omitted otherwise |
| `feedback_text` | Optional. The developer's feedback words; written by `address-ai-comments` only |
| `proof_key` | Optional. The review thread's key, `["gh:<owner>/<repo>:<root comment id>", <position>]`, so the comment's outcome and its escape list as one learning; written by `address-pr-comments` only, which owns the rule |

- Never set `learning_outcome` from an address skill; only the developer's decision in an `improve-from-user` run sets it.
  - [Why] The learning readers drop a record that carries it from the queue, so an address skill that set it would close a learning nobody decided.

- The script refuses a `learning_outcome` that is empty, blank or not text, with exit 2 and a stderr line naming the field, and appends nothing.
  - [Why] The readers match the decision by its text prefix, so a non-text value would crash them and a blank one would read as undecided.

- The script refuses a `landed_at` that is not text in the UTC `Z` time format, with exit 2 and a stderr line naming the field, and appends nothing.
  - [Why] The readers compare landing dates as UTC times, so any other text would misorder.

- The script refuses a `pre_existing` that is anything but `true` (`false` included), the same way.
  - [Why] The mark means "already there", so a record without it omits the field.

- The script refuses a `feedback_text` that is empty, blank or not text, the same way.
  - [Why] The readers match it against a transcript item's whitespace-normalized text, so a blank value would match any empty item and a non-text one would crash them.

- A finding that fixes a `tasklist.md` entry carrying a finding identity writes its record under that entry's `finding_id` and `catch_position`.
  - [Why] The latest-wins merge then closes the Pre-Existing learning that entry came from.

- Omit a skill-built field that does not apply - never write an empty placeholder.
  - [Why] A blank cannot tell an absent sha from a lost one.

- The script's git fields (`commit_stamp`, `frozen_code`, `repo`, `branch`, `cwd`) are always written, `null` when git cannot supply them.
  - [Why] A null says "git could not say", never a skipped key.

## Append failures

- On exit 1 (failed queue write), warn naming every finding whose append failed, listed together in the run's report, and do not fail the run.
  - [Why] Only the learning record is lost, and the warning keeps that visible.

- Still apply the finding and post its reply after a failed append.
  - [Why] The developer's fix must not wait on the learning queue.

- Leave an `address-ai-comments` code-file marker unstripped after a failed append.
  - [Why] The strip comes only after the record exists (`../../address-ai-comments/references/marker-lifecycle.md`, "Order of writes"), so the next run finds the marker.

- On exit 2 (bad input), report an input error naming the finding, not a queue failure.
  - [Why] The skill built a bad record, and retrying the write cannot fix it.

- Never append a second record, or re-handle the finding, for a finding that already has an outcome line, even after the store deleted its day file.
  - [Why] The outcome line proves the finding was handled; a deleted day file does not undo that.

- Except the one missing record for a finding whose code-file marker is still in its file: write that record once, strip the marker, and apply nothing.
  - [Why] The marker means the first append failed, so only the record is missing.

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

- Record `SKIPPED (user skipped it)` for a finding left unmarked in marked mode, or outside the developer's typed selection.

- That record is decided by `developer` and carries no evidence and no `no_evidence` flag.
  - [Why] The developer's silence is a decision needing a final record.

  - [Example] Under a floor selection a finding below the floor reads `SKIPPED (user skipped it)` even when it carries an `AI!:` mark - the mark does not count outside the selection.

- Write no outcome line and no record for an unmarked finding in a verdict file whose source the run did not select.

- Write no outcome line and no record for a finding headed `[Done]` that has no outcome line.
  - [Why] A record would claim a decision nobody made.

## One final record per finding

Every run ends with exactly one final record per finding, or the finding appears in one of these three lists of the run report:

- Failed to apply, pending retry.
- A failed record write, named in the run's warning so it is never silently missing.
- Held for the developer, with its evidence.

- Exception: a PR-comment finding that groups N review threads writes N final records, one per thread, each with its own thread's `proof_key`.
  - [Why] The key names one thread, so one record cannot join the escape lists of N threads.
