# Mark grammar and outcome record - shared by the three address skills

`address-verdicts`, `address-pr-comments` and `address-ai-comments` read the developer's marks by this one grammar and write the same outcome record. Each skill points here and never restates it.

## Mark grammar

A mark is `AI!`, `AI` or `AI?`, a colon, then free text. An optional severity tag may lead it: `[Important] AI!: <message>`.

| Mark | Reads as | The address skill |
|---|---|---|
| `AI!: <message>` | An instruction for the fix | Applies the finding the way the message says |
| `AI: <note>` | A note the AI judge weighs | The judge decides which of the outcomes below the note leads to |
| `AI?: <question>` | A question about the finding | The judge answers in the verdict file and closes the finding in the same step |

- Close every marked finding with an outcome in the step that handles it - never leave one waiting for a follow-up.
  - [Why] A finding with no outcome has no final record, and nothing else would ever write one.

- Under `--auto`, the judge answers an `AI?` the same way and never stops to ask the developer.

### What each mark leads to

| Mark and what it says | Outcome line | Decided by |
|---|---|---|
| `AI!: <message>`, applied | `APPLIED (<sha>) - per the note: <message>` | developer |
| `AI: <note>` and the judge changes code | `APPLIED (<sha>)` | AI judge |
| `AI: <note>` says the finding is wrong, the judge verifies it | `INVALID (<why>)`, evidence directly below | AI judge |
| `AI: <note>` says the finding is wrong, the judge finds it right | `SKIPPED (<why the judge disagrees with the note>)`, evidence below | AI judge |
| `AI: <reason>` asks not to apply it, no later fix wanted | `SKIPPED (<reason>)` | developer |
| `AI: <note>` asks for the fix in a later change | `SKIPPED (deferred: <where it will be fixed>)`, the judge's evidence below | developer |
| `AI?: <question>`, answer changes nothing | `SKIPPED (<answer summary>)`, evidence below | AI judge |
| `AI?: <question>`, answer leads to a code change | `APPLIED (<sha>)` | AI judge |
| `AI?: <question>`, answer shows with evidence the finding is wrong | `INVALID (<answer summary>)`, evidence below | AI judge |
| `AI?: <question>` on a valid finding, the question rests on a wrong premise | `SKIPPED (<answer summary>)`, evidence below, never INVALID | AI judge |

- Write the judge's answer to an `AI?` into the verdict file, whichever outcome follows.
  - [Why] The answer is the developer's reply and the record's teaching context, and the outcome line alone holds only a summary.

- When a `[Important] AI!: ...` style severity rides in the mark, the record carries that severity with source `developer`, and keeps the reviewer's own severity beside it.
  - [Example] A reviewer-rated `[Nit]` finding marked `[Important] AI!: apply this if the cache is shared` records severity `Important`, source `developer`, reviewer severity `Nit`.

- A deferral's `SKIPPED (deferred: <where>)` stays apart from every other SKIPPED, and the thread reply `address-pr-comments` posts carries the judge's evidence.

## Outcome record

Each address skill appends one self-contained record per finding to the learning queue, once the finding's outcome is final. Field names are snake_case and every time is UTC ISO-8601 ending in `Z`, such as `2026-11-22T14:03:00Z`.

| Field | Holds |
|---|---|
| `finding_id` | The finding's identity, the same on every record of that finding |
| `outcome` | `APPLIED`, `SKIPPED` or `INVALID` |
| `sha` | The fix commit, for `APPLIED` |
| `reason` | The reason for `SKIPPED`, or the why for `INVALID` |
| `evidence` | The `path:line`, command output or doc link under the outcome line |
| `raised_by` | The AI review skill by name, a teammate's GitHub login, or `developer` |
| `decided_by` | `developer` or `ai_judge` |
| `severity` | The severity at outcome time |
| `severity_source` | `developer`, `reviewer` or `assumed` |
| `reviewer_severity` | The reviewer's severity, kept beside a developer-given one |
| `developer_note` | The text after the mark, when one exists |
| `pr` | The branch's PR; with no PR yet, `repo` and `branch` instead |
| `captured_at` | When the record is written, UTC `Z` |
| `session_id` | The id of the Claude Code session that wrote the record |

- Omit a field that does not apply - never write an empty placeholder.
  - [Why] A reader of the queue cannot tell an absent sha from a lost one when both are blank.

### One final record per finding

Every run ends with exactly one final record per finding, or the finding appears in one of these three lists of the run report:

- Failed to apply, pending retry.
- A failed record write, named in the run's warning so it is never silently missing.
- Held for the developer, with its evidence.
