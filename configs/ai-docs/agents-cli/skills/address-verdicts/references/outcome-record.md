# Outcome record

`address-verdicts`, `address-pr-comments`, `address-ai-comments` and the reviewer tail write the same outcome record. Marks and outcome lines are in `mark-grammar.md`. Reopen and failure rules are in `outcome-reopening-and-failures.md`.

Each address skill builds one self-contained record per finding once its outcome is final, and pipes it as one JSON object on stdin to `~/unix-utils/configs/ai-docs/agents-cli/scripts/append-learning-record.py --stamp <the finding's commit stamp>`, which adds `commit_stamp`, `frozen_code`, `repo`, `branch` and `cwd` and appends it to the gitignored learning queue. Fields are snake_case and every time is UTC ISO-8601 ending in `Z`, such as `2026-11-22T14:03:00Z`.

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
| `pre_existing` | Optional. Only `true`, written when the finding's heading tags include `[Pre-Existing]`; omitted otherwise |
| `feedback_text` | Optional. The developer's feedback words; written by `address-ai-comments` only |
| `proof_key` | Optional. The review thread's key, `["gh:<owner>/<repo>:<root comment id>", <position>]`, so the comment's outcome and its escape list as one learning; written by `address-pr-comments` only, which owns the rule |

- Never set `learning_outcome` from an address skill; only the developer's decision in an `improve-from-user` run sets it.
  - [Why] Learning readers drop records with that field, which would close a learning before anyone decided.

- The script refuses these with exit 2 and a stderr line naming the field, and appends nothing:
  - A `learning_outcome` or `feedback_text` that is empty, blank or not text.
  - A `landed_at` that is not text in the UTC `Z` format.
  - A `pre_existing` other than `true` (`false` included).

  - [Why] Readers match, order and read these fields by exact shape, so any other value crashes or misleads them.

- A finding that fixes a `tasklist.md` entry carrying a finding identity writes its record under that entry's `finding_id` and `catch_position`.
  - [Why] The latest-wins merge then closes the Pre-Existing learning that entry came from.

- Omit a skill-built field that does not apply - never write an empty placeholder.
  - [Why] A blank cannot tell an absent sha from a lost one.

- The script's git fields (`commit_stamp`, `frozen_code`, `repo`, `branch`, `cwd`) are always written, `null` when git cannot supply them.
  - [Why] A null says "git could not say", never a skipped key.

## Other record rules

For an AI-authored verdict mark identified by [marker provenance](marked-selection.md#ai-marker-provenance), set `decided_by: ai_judge` and omit `developer_note`. Keep an acted-on instruction in the verdict outcome where the mark grammar calls for it. The applying skill writes the final record.

What a failed append does is in `outcome-reopening-and-failures.md`, "Append failures". The severity source rules (`developer`, `reviewer`, `assumed`) and the `SKIPPED (user skipped it)` rules for unmarked and unselected findings are in `outcome-severity-and-unselected.md`. Both are in this folder.

## The `proof_key` of a PR comment

`address-pr-comments` writes each record's `proof_key` as `["gh:<owner>/<repo>:<id>", <position>]`.

- `<id>` is the REST id (GraphQL `databaseId`) of the thread's first comment, never the GraphQL thread node id; a top-level comment uses its own id.
  - [Why] The escape side keys a PR comment by `in_reply_to_id or id`, so only that id joins its outcome and escape.

- `<position>` is that comment's 1-based order among the thread's comments the record covers, the count the escape side makes.

## One final record per finding

Every run ends with exactly one final record per finding, or the finding appears in one of these three lists of the run report:

- Failed to apply, pending retry.
- A failed record write, named in the run's warning so it is never silently missing.
- Held for the developer, with its evidence.

- Exception: a PR-comment finding that groups N review threads writes N final records, one per thread, each with its own thread's `proof_key`.
  - [Why] The key names one thread, so one record cannot join the escape lists of N threads.
