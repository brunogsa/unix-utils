# Run count and extra flags

Read this when `--issue` or `--runs` is passed, when a flag is not one `SKILL.md`'s Usage list names, and every run before §3 dispatches, to rate the tier and set N.

## Extra flags

- `--issue <ref>` - a Jira or Linear URL or key, forwarded to every `auto-review` leg run as the pipeline's `Issue ref` input, replacing the automatic extraction of issue references.
  - Why: a caller whose PR text lacks the issue link, such as `/pr-review --issue`, points the review at the right issue.

- `--runs <n>` - how many times the defect-hunting legs run, instead of the tier default in "Run count by tier".
  - `<n>` is an integer from 1 to 3, never clamped.
    - Anything else (`-1`, `0`, `4`, `2.5`, `two`) exits non-zero with an error naming the allowed range 1-3.

    - It does so before any leg starts.

  - The developer's own command may go below the tier default.

  - An unattended caller's value below the tier default is rejected once the rating sets the default, before any defect-hunting run starts.
    - The legs already running stop, with no retry and no leg-failure finding.

    - The run exits non-zero with a verdict naming the passed count and the tier default.

- Any flag this list does not name exits non-zero with an error before any leg starts.
  - A flag the skill does not know is never dropped silently, since the developer would believe it took effect.

## Risk tier

The branch's risk tier comes from the `review-risk` skill, the one tier source. Rate with it over the whole branch diff and any concern text the developer passed, and add the line `Tier: <Low|Medium|High>` to `stamp.md`, the rating `review-risk` returned for `<REVIEWED>`, and write it in the §6.2 description refresh too. Never invent a tier here.

## Run count by tier

The defect-hunting legs are the eight lens legs (correctness and security among them) plus bug hunt, all run by the `auto-review` leg. They run N times, and every other leg runs once per review.

The `--runs` flag sets N; without it the tier sets N and the depth below:

| Tier | N | Evidence the review requires | Files `code-review-guide` lists |
|---|---|---|---|
| Low | 1 | CI's badges count for the checkers CI runs; any other checker is pasted verbatim | none |
| Medium | 2 | one real run of the changed path, pasted verbatim | at most 2 |
| High | 3 | a prod-like E2E run of every scenario, external services mocked | at most 4 |

- The defect-hunting legs and the verification-evidence leg wait for the rating, since it sets N and the evidence depth. The other legs that run once start without waiting.

- Each run is its own fresh invocation of the pipeline. The run count never reaches `code-review-pipeline`.

- A branch with no PR still gets the verdict: it holds the findings and no read list, and that is not a failure and raises no finding.
  - The read list belongs to `code-review-guide`, which needs a PR number.
