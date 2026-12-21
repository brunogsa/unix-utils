# Outcome record

Use [parse-ai-markers](../../parse-ai-markers/SKILL.md) to interpret the developer's mark.

Once the outcome is final, each address skill builds one self-contained record per finding. Pipe it as a single JSON object on stdin to `~/unix-utils/configs/agents-cli/scripts/append-learning-record.py --stamp <the finding's commit stamp>`.

The script adds `commit_stamp`, `frozen_code`, `repo`, `branch` and `cwd` and appends the record to the gitignored learning queue.

Use snake_case for fields and UTC ISO-8601 ending in `Z` for times, such as `2026-11-22T14:03:00Z`.

| Field | Holds |
|---|---|
| `finding_id` | The finding's identity, the same on every record of that finding |
| `outcome` | `APPLIED`, `SKIPPED` or `INVALID` |
| `sha` | The fix commit, for `APPLIED` |
| `reason` | Why the finding was marked `SKIPPED` or `INVALID` |
| `evidence` | The `path:line`, command output or doc link under the outcome line |
| `raised_by` | The AI review skill's name, a teammate's GitHub login or `developer`. Never credit an AI skill for a human's finding. |
| `finding_author_kind` | `human` or `ai` according to who raised the finding. A later judge's decision never changes the author. |
| `written_by` | The name of the skill that wrote the record, such as `quality-gate` or `address-verdicts` |
| `supersedes` | The `finding_id` and `captured_at` of the earlier record this one replaces, kept after that record is consumed or deleted |
| `overruled` | The judge's earlier `SKIPPED` or `INVALID` ruling, with its reason, when the developer reopened it |
| `no_evidence` | `true` when an `INVALID`, or a `SKIPPED` the AI judge wrote, has no evidence below it |
| `decided_by` | `developer` or `ai_judge` |
| `severity` | The severity at outcome time |
| `severity_source` | `developer`, `reviewer` or `assumed` |
| `reviewer_severity` | The reviewer's severity, kept beside a developer-given one |
| `developer_note` | The text after the mark, when one exists |
| `pr` | The branch's PR. Omit it if there is no PR yet. The script adds `repo` and `branch` and rejects records that supply them. |
| `captured_at` | When the record is written, UTC `Z` |
| `session_id` | The ID of the Claude Code or Codex session that wrote the record. For Codex use the ID in the rollout's `session_meta`. |
| `learning_outcome` | Optional. The developer's decision on the learning, supplied by improve-from-user, such as `change landed` |
| `landed_at` | Optional. When the fix landed, in UTC ending in `Z`. Write this on the later landing record, never on the first record. |
| `pre_existing` | Optional. Set to `true` when the finding's heading includes `[Pre-Existing]`. Omit otherwise. |
| `feedback_text` | Optional. Exact developer feedback. PR workflows include its marker. Local file workflows preserve the text following the mark for transcript matching. Omit for AI-generated marks. |
| `proof_key` | Optional. The thread key `["gh:<owner>/<repo>:<root comment id>", <position>]` pairs a comment's outcome with the missed issue as one lesson. Only `address-pr-comments` defines and writes it. |

- Never set `learning_outcome` from an address skill. Only the developer's decision in an `improve-from-user` run sets it.
  - [Why] Later runs skip records with that field, so the lesson would disappear before anyone decided it.

- The script rejects the following values, names the field on stderr and exits 2 without appending anything.
  - A `learning_outcome` or `feedback_text` that is empty, blank or not text.
  - A `landed_at` that is not text in the UTC `Z` format.
  - A `pre_existing` other than `true` (`false` included).

  - [Why] Programs rely on these exact formats to match, sort and read records. Other values can cause errors or crashes.

- When a finding fixes a `tasklist.md` entry with a finding identity, record it under the entry's `finding_id` and `catch_position`.
  - [Why] The merge keeps the latest record for that ID and position, closing the original Pre-Existing lesson.

- Omit fields the skill supplies when they do not apply. Never write empty placeholders.
  - [Why] An empty value makes a missing SHA indistinguishable from a lost one.

- The script always writes the Git fields (`commit_stamp`, `frozen_code`, `repo`, `branch`, `cwd`). It uses `null` for values Git cannot supply.
  - [Why] A `null` distinguishes "git could not say" from a skipped key.

## Other record rules

For an AI-authored verdict mark set `decided_by: ai_judge` and omit `developer_note` and `feedback_text`. Keep an acted-on instruction in the verdict outcome where applicable. The applying skill writes the final record.

Report a failed append and keep the marker for retry. Preserve the severity and its source (`developer`, `reviewer`, or `assumed`) from the caller.

## The `proof_key` of a PR comment

`address-pr-comments` writes each record's `proof_key` as `["gh:<owner>/<repo>:<id>", <position>]`.

- Use the REST id (GraphQL `databaseId`) of the thread's first comment for `<id>`. A top-level comment uses its own id. Never use the GraphQL thread node id.
  - [Why] Only `in_reply_to_id or id` matches the comment's outcome to the issue the earlier review missed.

- For `<position>`, number only the thread comments the record covers, starting at 1. This matches how the missed issue is counted.

## One final record per finding

End the run with exactly one final record per selected finding that requires one. Otherwise include the finding in one of the three lists in the run report.

- Failed to apply, pending retry.
- Record write failed. Name the failure in the run warning.
- Held for the developer, with its evidence.

- For a PR-comment finding that groups N review threads, write N final records. Give each record its own thread's `proof_key`.
  - [Why] One key names one thread. A single record cannot match the missed issues in all N threads.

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
