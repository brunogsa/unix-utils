# Mark grammar and outcome record

`address-verdicts`, `address-pr-comments` and `address-ai-comments` read the developer's marks by this one grammar. They, quality-gate's fix judge and the code-reviewer tail write the same outcome record. Each one points here and never restates it.

## Mark grammar

A mark is `AI!`, `AI` or `AI?`, a colon, then free text. An optional severity tag may lead it: `[Important] AI!: <message>`.

A legacy mark is still read: a verdict heading tag `[AI!]` or `[AI! <message>]` reads as `AI!:`, and a code-file `AI!` or `AI?` with no colon reads as `AI!:` or `AI?:`.

| Mark | Reads as | The address skill |
|---|---|---|
| `AI!: <message>` | An instruction for the fix | Applies the finding the way the message says |
| `AI: <note>` | A note the AI judge weighs | The judge decides which of the outcomes below the note leads to |
| `AI?: <question>` | A question about the finding | The judge answers in the verdict file and closes the finding in the same step |

- Close every marked finding whose apply or ruling succeeded with an outcome in the step that handles it - never leave one waiting for a follow-up.
  - [Why] A finding with no outcome has no final record, and nothing else would ever write one.

- A failed apply or judge follows "Runs that produce no outcome".

- Under each skill's no-prompt flag (`--no-ask`, `--auto-solve`), the judge answers an `AI?` the same way and never stops to ask the developer.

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

- When the developer gives no severity and the reviewer rated the finding, the record carries the reviewer's severity with source `reviewer`.
  - [Why] The reviewer's rating is the best severity on hand, and the source tells a reader it was not the developer's call.

  - [Example] Finding `### 2. [Recommended][correctness] Unbounded retry` marked `AI!:` with no severity records severity `Recommended`, source `reviewer`.

- When neither the developer nor the reviewer gave a severity, assume one of `Important`, `Recommended` or `Nit` from the severity definitions and record source `assumed`.
  - [Why] A record with no severity cannot be ranked, and the source keeps a guess apart from a rating a person made.

  - [Example] A code-file marker `# AI!: retry once` with no severity records one of the three, source `assumed`.

- Record `SKIPPED (user skipped it)` for a finding left unmarked in marked mode, or outside the developer's typed selection.

- That record is decided by `developer` and carries no evidence and no `no_evidence` flag.
  - [Why] The developer's silence is a decision, and it needs a final record like any other.

  - [Example] Under a floor selection a finding below the floor reads `SKIPPED (user skipped it)` even when it carries an `AI!:` mark - the mark does not count outside the selection.

- Write no outcome line and no record for an unmarked finding in a verdict file whose source the run did not select.

- Write no outcome line and no record for a finding headed `[Done]` that has no outcome line.
  - [Why] Such a finding is still open or already closed, so a record would claim a decision nobody made.

- When the judge's evidence shows a finding marked `AI: <note>` for a later fix is wrong, write `INVALID (<why>)` with that evidence, never a deferral.

- That record names `ai_judge` as `decided_by` and keeps the developer's note in `developer_note`.
  - [Why] A deferral records a valid finding to fix later, and a wrong finding has nothing to defer.

- A deferral's `SKIPPED (deferred: <where>)` stays apart from every other SKIPPED, and the thread reply `address-pr-comments` posts carries the judge's evidence.

## Outcome record

Each address skill builds one self-contained record per finding once the finding's outcome is final. No writer or queue file exists yet, so a run appends nothing and warns about nothing until the learning-queue change lands. Field names are snake_case and every time is UTC ISO-8601 ending in `Z`, such as `2026-11-22T14:03:00Z`.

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

- Omit a field that does not apply - never write an empty placeholder.
  - [Why] A reader of the queue cannot tell an absent sha from a lost one when both are blank.

### Reopening and missing evidence

- Writing an outcome line consumes the finding's mark, so a mark beside an outcome line was written after it.

- Reopen a `SKIPPED` finding when the developer writes `AI!:` or `AI:` on it, and write a new record with the same `finding_id` and a `supersedes` field pointing to the old one.
  - [Why] The old record may already be consumed, so the new one carries the link itself.

- Reopen a judge's `SKIPPED` or `INVALID` on `AI!:` or `AI:` the same way, and carry the judge's ruling in `overruled`.
  - [Why] The learning step needs to see the judge was wrong, and the ruling is the only place that says so.

  - [Example] `AI: <note>` on an `INVALID`: the judge acts on the note, and the new record still carries the `INVALID` ruling in `overruled`.

- On `AI?:` over a judge's ruling, the judge answers in the verdict file, the ruling stands, and the queue gains no record.
  - [Why] A question changes no outcome, so there is nothing new to record.

- On a pull request finding, a reopened outcome also gets a second reply on the source thread naming the new `APPLIED` outcome.
  - [Why] The thread already holds the first reply, and the reader there must see it changed.

- Still record an `INVALID`, or a `SKIPPED` the AI judge wrote, that has no evidence below it, with `no_evidence` set.
  - [Why] Dropping the record would lose the ruling, and the flag tells a reader the ruling is unsupported.

  - [Example] `INVALID (duplicate of finding 2)` with nothing below it records outcome `INVALID` and `no_evidence`.

  - [Example] A developer's `AI: not worth it` reads `SKIPPED (not worth it)` and has no `no_evidence` flag.

### One final record per finding

Every run ends with exactly one final record per finding, or the finding appears in one of these three lists of the run report:

- Failed to apply, pending retry.
- A failed record write, named in the run's warning so it is never silently missing.
- Held for the developer, with its evidence.

## Legacy severities

- Read a legacy `HIGH`, `MEDIUM` or `LOW` as `Important`, `Recommended` or `Nit` through 2026-12-31 UTC, and record the mapped severity with source `reviewer`.
  - [Why] The record vocabulary is the current one, and a legacy tag must not raise a parse error while old verdicts are still being worked.

  - [Example] `### 1. [HIGH][correctness] ...` applied at `2026-12-31T23:00:00Z` records severity `Important`, source `reviewer`.

- From 2027-01-01 UTC a legacy tag counts as no severity, so the record carries an assumed one with source `assumed`.
  - [Why] After the cut-off only the current tags are a reviewer's rating.

- Assume a severity, source `assumed`, for a marker severity that is not `Important`, `Recommended` or `Nit`, and list the marker and its severity in the run's warning.
  - [Why] A silent guess hides that the developer's tag was not understood.

  - [Example] `# [Critical] AI!: retry once` records one of the three, source `assumed`, and the warning names the marker and `[Critical]`.

## Marks that are not acted on

- List a malformed mark in the run's warning with its file and the mark text, and apply nothing from it.
  - [Why] Silently ignoring it leaves the developer waiting on a change that will never come.

  - [Example] `# AI!?: retry once` is not a marker, so the warning lists its file and `AI!?:`.

- Treat `AI:` or `AI?:` with no message as malformed and list it; an `AI!:` with no message applies its finding as written.
  - [Why] The finding text already carries the instruction for `AI!:`, while the other two leave the judge nothing to weigh or answer.

- Select no finding that has an outcome line and no mark written since: dispatch nothing and write no record.
  - [Why] Its outcome is already final, so a second run would write a second record for one decision.

  - [Example] A finding with `INVALID (<why>)` and no new mark stays out of `/address-verdicts all`.

- When a finding with an outcome line still has its code-file marker in its file, write the outcome's missing record, strip the marker, and apply nothing.
  - [Why] The outcome is already final, so applying again would write a second record for one decision.

- Keep a legacy tag beside an `INVALID (` line out of the run, write no record, and list it in the run's warning.
  - [Why] The tag and the ruling disagree, and only the developer can say which one stands.

## Runs that produce no outcome

- Write no verdict file and no record for a run with zero inputs, and say the run found no inputs.
  - [Why] An empty file or record would claim a decision nobody made.

- When an apply fails, write no record, keep the finding's mark, name it as failed in the run report, and retry it on the next run.
  - [Why] A failed apply is not an outcome, and the kept mark is what lets the next run find it.

  - [Example] Red tests, a coder that stalls or hits its turn cap, code that moved, and fix verification saying "not solved" each count as a failed apply.

- When a judge dispatch errors, stalls or hits its turn cap, handle it the same way: no record, mark kept, named as failed, retried next run.
  - [Why] No ruling came back, so nothing can be recorded.

- Treat a judge ruling as a judge failure, with the same handling, when it is `SKIPPED` with no reason or is none of `APPLIED`, `SKIPPED`, `INVALID` or cannot decide.
  - [Why] An unreadable ruling would otherwise land in the queue as a decision the judge never made.

  - [Example] `SKIPPED ()` for finding 2 leaves it with no outcome line, its mark kept, and the report names it as a judge failure.
