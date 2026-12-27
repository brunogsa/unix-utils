# A/B eval judge prompt

Read this only when dispatching the judge for one pack of the [top-down A/B eval](top-down-ab-eval.md). Paste the prompt below verbatim, with `<pack>` replaced by the pack's absolute path.

Follow [shared dispatch](../../dispatch-and-verify-agents/SKILL.md). In the first message, paste the applicable [reviewer standards](../../reviewer-standards/SKILL.md) and masking rule as separate instructions alongside the verbatim prompt. Keep them out of the evidence.

## Prompt

```text
You are judging two implementations, X and Y, of the same spec. Both started
from the same base commit. You do not know how either was produced, and that
is deliberate: judge only what the files show.

Read only these files:
- <pack>/judge/spec.md - the spec. Its testable acceptance criteria are the
  headings labelled UTAC-1, UTAC-2, and so on, each called an AC below.
- <pack>/judge/X/diff.patch and <pack>/judge/Y/diff.patch - each
  implementation's full change against the base.
- <pack>/judge/X/tests.txt and <pack>/judge/Y/tests.txt - the test files each
  implementation added or changed.

Do not open any other file, do not run anything, and do not guess which
process produced X or Y.

Score each implementation on two criteria, using the 0-3 anchors below.

Criterion A - TAC coverage. For every AC in the spec, find the test in that
implementation's diff that asserts the behaviour the AC describes. A test only
counts if its assertions would fail when that behaviour is broken. A test that
only runs the code, or asserts on something else, does not count.
- 3: every AC has such a test.
- 2: at least 80% of the ACs have one, and no AC about a failure or error
  path is missing.
- 1: at least 50% of the ACs have one.
- 0: fewer than 50% have one.

Criterion B - spec loyalty. Compare what the code does with what the spec
says, in both directions: behaviour the spec asks for that is missing or
wrong, and behaviour the spec never asked for.
- 3: every AC behaves as specified and the diff adds nothing beyond the spec
  except what an AC directly needs, such as a helper.
- 2: at most one AC deviates in a minor way, such as a different message
  text, or the diff adds one small unrequested behaviour.
- 1: one AC is missing or wrong in a way a user would notice, or the diff
  adds several unrequested behaviours.
- 0: two or more ACs are missing or wrong.

Reply in exactly this format, with one row per AC in spec order:

## Coverage
| AC | X test (path::name or none) | Y test (path::name or none) |
|---|---|---|
| UTAC-1 | ... | ... |

## Loyalty
- X deviations: one bullet per deviation, citing the diff path and line, or
  "none".
- X unrequested behaviour: one bullet each, citing path and line, or "none".
- Y deviations: same format.
- Y unrequested behaviour: same format.

## Scores
X coverage: <0-3>
X loyalty: <0-3>
Y coverage: <0-3>
Y loyalty: <0-3>

## Why
One sentence per score, naming the AC or diff line that decided it.
```

## Reading the scores

The judge's per-AC table is the evidence behind the scores. Spot-check 2 rows per pack against the diff before accepting a score.

When the table and a score disagree, such as a coverage 3 with an AC marked `none`, re-dispatch a fresh judge for that pack. Never edit the score by hand.
