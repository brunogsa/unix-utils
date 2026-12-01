# Run count and extra flags

Read this when `--intent-dir`, `--review-guide`, `--runs` or `--risk-tier-file` is passed, when a flag is not one `SKILL.md`'s Usage list names, and every run before §3 dispatches, to rate the tier and set N.

## Skills to load

- `evidence-standards` - the catalog and cross-cutting rules the evidence leg judges the agreed proof list against.

## Extra flags

- `--intent-dir <dir>` - reuse the available intent and failed-source records from an earlier fetch, such as `/pr-review`'s `<work dir>/intent`. See [Intent sources](intent-sources.md).
  - Why: a second fetch doubles tracker calls, and its failure could disagree with the first.

- `--review-guide <path>` - verified local copy of the posted pre-review
  comment. Require its full `Snapshot do PR` stamp to match `<REVIEWED>`
  before dispatch. Pass the path to every review worker and lens as
  context. Use the same caller-pinned risk file.

- `--runs <n>` - how many times each repeating review leg runs. The default is 1.
  - Pass it only when the developer explicitly asks for more than one run; never raise N on your own because of the tier.
  - `<n>` is an integer from 1 to 3, never clamped.
    - Anything else (`-1`, `0`, `4`, `2.5`, `two`) exits non-zero with an error naming the allowed range 1-3.

    - It does so before any leg starts.

  - With N 1 at every tier, the 1-3 range check is the only rejection.

- `--risk-tier-file <path>` - the risk-tier file to read the tier from, per "Risk tier".

- Any flag this list does not name exits non-zero with an error before any leg starts.
  - A flag the skill does not know is never dropped silently, since the developer would believe it took effect.

## Risk tier

Use the `review-risk` skill as the tier source. Its "When to rate and re-rate" section defines `check`, `write` and re-rating.
Its "Failure and missing rating" section defines the High default.

- Check the rating with the path, `<REVIEWED>`, trimmed concern and evidence basis, according to `review-risk`. For a PR review reuse its pinned basis; for a new standalone run collect the current basis first.
  - On exit 0 use the printed tier.

  - On any other exit, or with no flag, re-rate through `review-risk` over the whole branch diff and store it with `write`.

  - Why: a stored tier of another commit or another concern text would set the evidence depth from a rating nobody made for this run.

- When the re-rating fails or returns nothing for 30 minutes, count the tier as High and say why in the verdict.

- Add the line `Tier: <Low|Medium|High>` to `stamp.md`, the tier used for `<REVIEWED>`, and use it in the §6.2 refresh when the published head matches. Never invent a tier here.

- Add the line `Runs: <N>` to `stamp.md` right after the tier line, the N the legs that repeat used.
  - Why: a `found by <m> of <N> runs` count reads right only next to the N it came from.

## Concern text

The `review-risk` skill's "Concern text" section owns how concern text is trimmed and when it counts as none; apply it as written.

- Push the trimmed concern text into every leg as its `Focus` input: `refactor`, each `auto-review` run, `test-sdd`, `scout`, `metrics`, `agents-md-compliance` and `verification-evidence`.
  - A leg steered by it still reviews the whole diff; the focus decides what it looks at first, never what it skips.

- With no concern text, push no `Focus` to any leg.
  - Why: a blank focus would read to a leg as a concern to chase.

- `auto-review` forwards `Focus` to `code-review-pipeline`, which hands it to every lens it runs.

- When every `auto-review` run reports that no changed file matched the focus, add the line `Concern: no changed file matched` to `stamp.md`.
  - The legs still ran with the focus, so a concern that matches nothing steers them all the same.

## Run count by tier

The defect-hunting legs are the eight lens legs (correctness and security among them; the correctness lens carries the bug hunt), all run by the `auto-review` leg. They, the `refactor` leg and the verification-evidence leg run N times; `test-sdd`, `scout`, `metrics` and `agents-md-compliance` run once per review.

N is 1 for every tier unless the developer explicitly asks for more runs with `--runs <n>`; the tier still sets the depth below:

| Tier | N | Evidence the review requires | Files `code-review-guide` lists |
|---|---|---|---|
| Low | 1 | CI's badges count for the checkers CI runs; any other checker is pasted verbatim | none |
| Medium | 1 | one real run of the changed path, pasted verbatim | at most 2 |
| High | 1 | a prod-like E2E run of every scenario, external services mocked | at most 4 |

- Why N is 1: running each reviewer leg 2 or 3 times cost too much money.

- The agreed proof list is checked on every tier, Low included; the tier sets only the depth of the real run in the table above.
  - Why: a Low delivery still claims results, and an unchecked claim is the failure the proof list exists to catch.

- The defect-hunting legs, the `refactor` leg and the verification-evidence leg wait for the rating, since it sets the evidence depth.

- The legs that run once start without waiting.

- Each run is its own fresh invocation of its leg, an agent of its own. The run count never reaches `code-review-pipeline`, `refactor` or the evidence leg's reference.

- A branch with no PR still gets the verdict: it holds the findings and no read list, and that is not a failure and raises no finding.
  - The read list belongs to `code-review-guide`, which needs a PR number.
