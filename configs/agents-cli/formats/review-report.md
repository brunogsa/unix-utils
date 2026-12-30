# Review report

Standalone reports use `review_<skill>_<branch>_<timestamp>.md` unless the caller specifies a different path.

## Standalone review

```markdown
# Review: <branch> vs <base-branch>

## Findings

<numbered findings in severity order>
```

The heading identifies the current and base branches. Each [finding](finding/FORMAT.md) has a sequential number. Group any action items by file, then severity. The review guide is a separate PR comment. Omit the signature footer.

Include reasons for merged and dropped candidates. If no findings remain, state that explicitly. Identify any gaps in the evidence.

The [posted-thread](finding/finding-variants.md#posted-thread-report) and [planned-test](finding/finding-variants.md#planned-test-report) variants supply their own headings and fields.

## Local check results

In local metrics and final quality gate reports, put this section before `## Findings`. Give each expected check one row. The gate keeps the metric rows and adds its other checks once. Omit an overall score.

| Check | Result | Evidence or reason |
| --- | --- | --- |
| <check> | Passed | <observed result and source> |
| <check> | Failed | <unmet requirement and source> |
| <check> | Excluded | <why it does not apply and who or what permits the exclusion> |
| <check> | Missing | <expected result that was never recorded> |

A required check blocks approval when it fails or its result is missing. A skipped check without an authorized exclusion counts as missing.

## Merged quality gate report

When a re-review finds only base merges and no new intent finding, the checkpoint contains only the intent-only stamp, empty `## Findings` and final `## Unreviewed commits`.

All other merged reports have these parts in order.

1. A stamp starts with `Reviewed commit: <REVIEWED>`, a blank line, `Tier: <tier>` and `Runs: <N>`. Optional fields cover prior unreviewed commits, intent digest and intent-only scope.

2. List tooling problems and failed runs when present, then [local check results](#local-check-results).

3. `## Findings` continues numbering after the tooling problems. Each [merged finding](finding/finding-variants.md#selection-and-outcomes) has one route.

4. `## Dropped` records excluded findings. `## Human attention` and `## What the checks miss` follow in that order.

5. `## Unreviewed commits` is always last. List the commits since review or `none`. Pending publication details and triage provenance belong before this heading.

The stamp alone cannot distinguish a finished report from an interrupted review.
