# Run count and extra flags

Read this before each §3 dispatch to rate the tier and set N. Also consult it for `--intent-dir`, `--review-guide`, `--runs`, `--risk-tier-file` or flags missing from `SKILL.md`'s Usage list.

## Extra flags

- `--intent-dir <dir>` reuses available intent and failed-source records from an earlier fetch, such as `/pr-review`'s `<work dir>/intent`. See [Intent sources](intent-sources.md).
  - Why: a second fetch doubles tracker calls, and its failure could disagree with the first.

- `--review-guide <path>` supplies a verified local copy of the posted pre-review comment. Require its full `Snapshot do PR` stamp to match `<REVIEWED>` before dispatch.
  Pass the path to every review worker and lens as context. Use the same caller-pinned risk file.

- `--runs <n>` sets how often each repeating review leg runs. The default is 1.
  - Pass it only when the developer explicitly requests multiple runs. Never raise N based on tier.
  - `<n>` is an integer from 1 to 3, never clamped.
    - Anything else (`-1`, `0`, `4`, `2.5`, `two`) exits non-zero with an error naming the allowed range 1-3.

    - It does so before any leg starts.

  - With N 1 at every tier, the 1-3 range check is the only rejection.

- `--risk-tier-file <path>` supplies the file to read as described in "Risk tier".

- Any flag named in neither the main skill's Usage section nor this list exits non-zero with an error before any leg starts.
  - A flag the skill does not know is never dropped silently, since the developer would believe it took effect.

## Risk tier

Use the `rate-change-risk` skill as the tier source. Its "When to rate and re-rate" section defines `check`, `write` and re-rating.
Its "Failure and missing rating" section defines the High default.

- Check the rating against the reviewed SHA, concern, and evidence basis. Reuse the pinned PR basis when supplied.
  - On exit 0 use the printed tier.

  - On any other exit, or with no flag, re-rate through `rate-change-risk` over the whole branch diff and store it with `write`.

  - A rating for a different commit or concern could set the wrong evidence requirements for this run.

- When the re-rating fails or returns nothing for 30 minutes, count the tier as High and say why in the verdict.

- Add the line `Tier: <Low|Medium|High>` to `stamp.md`, the tier used for `<REVIEWED>`, and use it in the §6.2 refresh when the published head matches. Never invent a tier here.

- Add `Runs: <N>` to `stamp.md` immediately after the tier line. Use the count the repeating legs ran.
  - Why: a `found by <m> of <N> runs` count reads right only next to the N it came from.

## Concern text

Follow the `rate-change-risk` skill's "Concern text" rules for trimming concern text and deciding when to treat it as absent.

- Pass the trimmed concern text to every leg in the prepared inputs.
  - Each leg still reviews the whole diff. The focus changes only what it reviews first.

- With no concern text, omit `Focus` for every leg.
  - Why: a blank focus would read to a leg as a concern to chase.

- When the prepared changed-path list has no match for the focus, add the line `Concern: no changed file matched` to `stamp.md`.
  - The legs still ran with the focus, so a concern that matches nothing steers them all the same.

## Run count by tier

The [dispatch table](prepare-and-dispatch.md#dispatch-the-reviews) identifies which skills run N times. N defaults to 1 at every tier. Only `--runs <n>` changes it. Repeat the judgment and reuse the prepared proof and context.

The risk tier controls [required proof](../../proof-review/SKILL.md) and the PR guide's read-list cap. Low lists no files, Medium at most 2, and High at most 4.

- For a branch without a PR, write the findings in the verdict without a read list. This omission is neither a failure nor a finding.
  - The read list belongs to the shared PR evidence renderer.
