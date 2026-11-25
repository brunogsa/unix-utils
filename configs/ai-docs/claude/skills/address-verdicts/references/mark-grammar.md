# Mark grammar

`address-verdicts`, `address-pr-comments` and `address-ai-comments` read the developer's marks by this one grammar. Each one points here and never restates it. The outcome record they write is in `outcome-record.md`, and the reopen and failure rules are in `outcome-reopening-and-failures.md`, both in this folder.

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

- A failed apply or judge follows "Runs that produce no outcome" in `outcome-reopening-and-failures.md`.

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

- When the judge's evidence shows a finding marked `AI: <note>` for a later fix is wrong, write `INVALID (<why>)` with that evidence, never a deferral.

- That record names `ai_judge` as `decided_by` and keeps the developer's note in `developer_note`.
  - [Why] A deferral records a valid finding to fix later, and a wrong finding has nothing to defer.

- A deferral's `SKIPPED (deferred: <where>)` stays apart from every other SKIPPED, and the thread reply `address-pr-comments` posts carries the judge's evidence.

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
