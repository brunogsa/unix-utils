# Delivery report

Each PR has a distinct `delivery-report_<slug>.md` in English at the delivery checkout root. The report stays untracked.

## Changelog

The report starts with `## Changelog`. Each change has one bullet.

```markdown
- <path:line> - <behavior change> - proof: <link or pending line>
```

For a prose-only change with unchanged flow, the proof field may cite the changed `path:line` for a score of 2/7.

## Proofs

Each agreed proof item below the changelog has a result, Planned Evidence Score, Required Score, Actual Evidence Score, commit stamp and relative link to the full capture in `proofs/`.

For TDD, include the RED entry link and GREEN commit. For a deployment result, include the deployed commit and environment.

The Actual Evidence Score comes from an independent assessment of surviving current evidence. Use `unassessed` when unavailable. Missing assessments and scores below the Required Score remain `NOT PROVEN`.

## Open items

Put `NOT PROVEN` and `PENDING AFTER DEPLOY` lines in fenced blocks dated YYYY-MM-DD. The form for a failed or unfinished deployment is

```text
NOT PROVEN: post-deploy check - actual <N>/7 or unassessed, required <M>/7 - deploy failed|not finished
```

Include the run link or merge SHA. Checks that require a merge or deployment stay `PENDING AFTER DEPLOY` until runnable. Include the required score, owner and timing. An unscored action needs only the action, owner and timing.

The Attention list identifies human-owned checks and actions with their owners and timing.
