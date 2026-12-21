# Learning record for a review finding

A record is one JSON object with snake_case fields. Times use UTC ISO-8601 ending in `Z`, such as `2026-11-22T14:03:00Z`. Omit inapplicable inputs. Empty placeholders obscure missing data.

| Field | Holds |
|---|---|
| `finding_id` | The finding's identity, the same on every record of that finding |
| `catch_position` | For a tasklist entry with a finding identity, preserve its original position alongside `finding_id` so the merge closes the right lesson. |
| `original_finding` | The original finding when available. |
| `answer` | The full answer when available. |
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
| `pr` | The branch’s PR. Omit it if there is no PR yet. |
| `captured_at` | When the record is written, UTC `Z` |
| `session_id` | The ID of the Claude Code or Codex session that wrote the record. For Codex use the ID in the rollout's `session_meta`. |
| `learning_outcome` | Optional. The developer's decision on the learning, supplied by improve-from-user, such as `change landed` |
| `landed_at` | Optional. When the fix landed, in UTC ending in `Z`. Write this on the later landing record, never on the first record. |
| `pre_existing` | Optional. Set to `true` when the finding's heading includes `[Pre-Existing]`. Omit otherwise. |
| `feedback_text` | Optional. Exact developer feedback. PR workflows include its marker. Local file workflows preserve the text following the mark for transcript matching. Omit for AI-generated marks. |
| `proof_key` | Optional. Only `address-pr-comments` writes `["gh:<owner>/<repo>:<root comment id>", <position>]` to pair a comment’s outcome with the missed issue as one lesson. |

## Identity and ownership

The append script owns `commit_stamp`, `frozen_code`, `repo`, `branch` and `cwd`. It rejects inputs containing any of these keys. Stored records include all five, with `null` for unavailable Git values.

An AI-authored mark has `decided_by: ai_judge` and neither `developer_note` nor `feedback_text`. The original author and the decision maker can differ.

Only the later learning batch supplies `learning_outcome`. An early value would hide the lesson from the developer because later batches skip decided records.

## PR thread identity

A finding that groups several PR threads has one record per thread. Each `proof_key` pairs the thread with the position of the comment covered by the record.

- Use the opening comment’s REST ID (GraphQL `databaseId`). A top-level comment uses its own ID.
- If the database ID is missing, omit the key and keep the record.
- Only `in_reply_to_id or id` matches the missed issue. The GraphQL thread node ID identifies a different object.
- Number only the thread comments covered by the record, starting at 1.

## Rejected values

The append script rejects the following values, names the field on stderr and exits 2 without appending anything.

- A `learning_outcome` or `feedback_text` that is empty, blank or not text.
- A `landed_at` that is not text in the UTC `Z` format.
- A `pre_existing` other than `true` (`false` included).

Programs rely on these exact formats to match, sort and read records. Other values can cause errors or crashes.
