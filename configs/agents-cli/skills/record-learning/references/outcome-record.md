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
| `reason` | The reason for `SKIPPED`, or the why for `INVALID` |
| `evidence` | The `path:line`, command output or doc link under the outcome line |
| `raised_by` | The AI review skill by name, a teammate's GitHub login, or `developer`; never an AI skill for a human raiser |
| `finding_author_kind` | `human` or `ai` according to who raised the finding. A later judge's decision does not change the raiser's provenance. |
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
| `learning_outcome` | Optional. The developer's decision on the learning, supplied by improve-from-user, such as `change landed` |
| `landed_at` | Optional. When the fix landed, a UTC time ending in `Z`; written on a later record (the landing record), never on the first one |
| `pre_existing` | Optional. Only `true`, written when the finding's heading tags include `[Pre-Existing]`; omitted otherwise |
| `feedback_text` | Optional. Exact developer feedback. PR workflows include its marker. Local file workflows preserve the text following the mark for transcript matching. Omit for AI-generated marks. |
| `proof_key` | Optional. The review thread's key, `["gh:<owner>/<repo>:<root comment id>", <position>]`, so the comment's outcome and its escape list as one learning; written by `address-pr-comments` only, which owns the rule |

- Never set `learning_outcome` from an address skill. Only the developer's decision in an `improve-from-user` run sets it.
  - [Why] Learning readers drop records with that field, which would close a learning before anyone decided.

- The script rejects the following values, names the field on stderr and exits 2 without appending anything.
  - A `learning_outcome` or `feedback_text` that is empty, blank or not text.
  - A `landed_at` that is not text in the UTC `Z` format.
  - A `pre_existing` other than `true` (`false` included).

  - [Why] Readers match, order and read these fields by exact shape, so any other value crashes or misleads them.

- When a finding fixes a `tasklist.md` entry with a finding identity, record it under the entry's `finding_id` and `catch_position`.
  - [Why] The latest-wins merge then closes the Pre-Existing learning that entry came from.

- Omit fields the skill supplies when they do not apply. Never write empty placeholders.
  - [Why] An empty value makes a missing SHA indistinguishable from a lost one.

- The script always writes the Git fields (`commit_stamp`, `frozen_code`, `repo`, `branch`, `cwd`). It uses `null` for values Git cannot supply.
  - [Why] A `null` distinguishes "git could not say" from a skipped key.

## Other record rules

For an AI-authored verdict mark set `decided_by: ai_judge` and omit `developer_note` and `feedback_text`. Keep an acted-on instruction in the verdict outcome where applicable. The applying skill writes the final record.

Report a failed append and keep the marker for retry. Preserve the severity and
its source (`developer`, `reviewer`, or `assumed`) from the caller.

## The `proof_key` of a PR comment

`address-pr-comments` writes each record's `proof_key` as `["gh:<owner>/<repo>:<id>", <position>]`.

- Use the REST id (GraphQL `databaseId`) of the thread's first comment for `<id>`. A top-level comment uses its own id. Never use the GraphQL thread node id.
  - [Why] The escape side keys a PR comment by `in_reply_to_id or id`, so only that id joins its outcome and escape.

- `<position>` is that comment's 1-based order among the thread's comments the record covers, the count the escape side makes.

## One final record per finding

End the run with exactly one final record per selected finding that requires one. Otherwise include the finding in one of the three lists in the run report.

- Failed to apply, pending retry.
- Record write failed. Name the failure in the run warning.
- Held for the developer, with its evidence.

- For a PR-comment finding that groups N review threads, write N final records. Give each record its own thread's `proof_key`.
  - [Why] The key names one thread, so one record cannot join the escape lists of N threads.
