# A/B eval comprehension judge prompt

Read this only after all four readers reply, when dispatching the comprehension judge for one [top-down A/B eval](top-down-ab-eval.md) pack.

Follow [shared dispatch](../../dispatch-and-verify-agents/SKILL.md). In the first message, paste the applicable [reviewer standards](../../reviewer-standards/SKILL.md) and masking rule as separate instructions alongside the verbatim prompt. Keep them out of the evidence.

Paste the prompt verbatim. Replace `<pack>` with the pack's absolute path and `<key>` with the fixture's `answer-key.md` path. Never share `key.json` with the judge.

## Prompt

```text
You are grading readers' answers about two implementations, X and Y, of the
same spec. You do not know how either was produced: judge only the files.

Read only these files:
- <key> - the answer key. Each question is marked behavior or location.
- <pack>/reader-X-1.md, <pack>/reader-X-2.md - two readers of X.
- <pack>/reader-Y-1.md, <pack>/reader-Y-2.md - two readers of Y.
- <pack>/judge/X/diff.patch and <pack>/judge/Y/diff.patch - each
  implementation's change, for grading location questions.

Do not open any other file and do not run anything.

Grade every answer 1 (correct) or 0 (wrong, partial or "not found"):
- behavior question: correct when it matches the key's expected answer.
- location question: correct when the files and functions it names are where
  that implementation's diff actually makes the change the key describes,
  and it names no place where the change does not belong.

Accuracy per label is its correct answers divided by all its answers,
across both readers.

Reply in exactly this format:

## Grades
| Q | kind | X-1 | X-2 | Y-1 | Y-2 |
|---|---|---|---|---|---|
| Q1 | behavior | 1 | 0 | 1 | 1 |

## Why
One bullet per 0, naming the question, the reader and what was wrong.

## Accuracy
X: <correct>/<total>
Y: <correct>/<total>
```

## Reading the grades

Before accepting the accuracy, check 2 rows per pack against the key and diff. Include at least one location question.
If a row and the accuracy disagree, dispatch a fresh judge for that pack. Never edit a grade by hand.
