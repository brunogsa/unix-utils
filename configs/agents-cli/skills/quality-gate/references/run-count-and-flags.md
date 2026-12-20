# Run count and extra flags

Read this when `--intent-dir`, `--review-guide`, `--runs` or `--risk-tier-file` is passed, when a flag is not one `SKILL.md`'s Usage list names, and every run before §3 dispatches, to rate the tier and set N.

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

- Any flag named in neither the main skill's Usage section nor this list exits non-zero with an error before any leg starts.
  - A flag the skill does not know is never dropped silently, since the developer would believe it took effect.

## Risk tier

Use the `rate-change-risk` skill as the tier source. Its "When to rate and re-rate" section defines `check`, `write` and re-rating.
Its "Failure and missing rating" section defines the High default.

- Check the rating against the reviewed SHA, concern, and evidence basis. Reuse the pinned PR basis when supplied.
  - On exit 0 use the printed tier.

  - On any other exit, or with no flag, re-rate through `rate-change-risk` over the whole branch diff and store it with `write`.

  - Why: a stored tier of another commit or another concern text would set the evidence depth from a rating nobody made for this run.

- When the re-rating fails or returns nothing for 30 minutes, count the tier as High and say why in the verdict.

- Add the line `Tier: <Low|Medium|High>` to `stamp.md`, the tier used for `<REVIEWED>`, and use it in the §6.2 refresh when the published head matches. Never invent a tier here.

- Add the line `Runs: <N>` to `stamp.md` right after the tier line, the N the legs that repeat used.
  - Why: a `found by <m> of <N> runs` count reads right only next to the N it came from.

## Concern text

The `rate-change-risk` skill's "Concern text" section owns how concern text is trimmed and when it counts as none; apply it as written.

- Pass the trimmed concern text to every leg in the prepared inputs.
  - A leg steered by it still reviews the whole diff; the focus decides what it looks at first, never what it skips.

- With no concern text, push no `Focus` to any leg.
  - Why: a blank focus would read to a leg as a concern to chase.

- When the prepared changed-path list has no match for the focus, add the line `Concern: no changed file matched` to `stamp.md`.
  - The legs still ran with the focus, so a concern that matches nothing steers them all the same.

## Run count by tier

The [dispatch table](prepare-and-dispatch.md#dispatch-the-reviews) identifies which skills run N times. N defaults to 1 at every tier. Only `--runs <n>` changes it. Repeat the judgment and reuse the prepared proof and context.

The risk tier controls [required proof](../../proof-review/SKILL.md) and the PR guide's read-list cap. Low lists no files, Medium at most 2, and High at most 4.

- A branch with no PR still gets the verdict: it holds the findings and no read list, and that is not a failure and raises no finding.
  - The read list belongs to the shared PR evidence renderer.
