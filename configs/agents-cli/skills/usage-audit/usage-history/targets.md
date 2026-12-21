# Per-Skill Cost Targets

This table explains the dollar cap for each skill invocation. To change a check, edit `cap-usd` in the skill's frontmatter.
Both `usage-audit` and `audit-session` read that value through `skill_caps.py`. See "Who reads this" below.

## Where these numbers come from

On 2026-08-16 the user set targets for a $1,000 monthly work budget, about $50 per weekday over 22 weekdays.
The baseline was a median of $78.05 and a mean of $127.51 per workday.

Most main sessions in the baseline used Opus. The targets assume the policy adopted that day. **Sonnet is the main-session default. Only `/advisor` uses Opus.**

An invocation on Opus will exceed most of these caps.

These **list-price targets** help compare usage across `usage-history/`. The Max 20x subscription charges a flat fee, so the targets do not predict charges per invocation.

## The targets

| Invocation | Target | Scope |
|---|---|---|
| Brainstorm, one phase, accepted | $5 | Either the why-phase (feeding spec) or the how-phase (feeding plan) - see note below |
| Spec generation (write) | $5 | Already brainstormed; `spec-writer` composing the first version from the brainstorm brief |
| Spec generation (edit) | $2 | `spec-editor` applying accepted review findings, feedback, or open-question answers to an existing spec |
| Plan generation (write) | $8 | Already brainstormed; `plan-writer` composing the first version from spec + brief |
| Plan generation (edit) | $3 | `plan-editor` applying accepted review findings, feedback, or open-question answers to an existing plan |
| Implement | $13 | With or without a spec/plan; excludes auto-review and quality-gate |
| Auto-review or pr-review | $8 | Either review path |
| Create-PR | $5 | PR title + description composition |
| Address PR comments | $5 | One pass responding to review feedback |

The PR total includes "brainstorm" twice because the `brainstorm` skill has two phases. The why-phase guides the spec. The how-phase guides the plan.

Each phase has a separate $5 target. A PR that uses both counts the $5 target twice.

## Derived: cost of one full PR

$5 (brainstorm-why) + $5 (spec write) + $5 (brainstorm-how) + $8 (plan write) + $13 (implement) + $8 (auto-review) + $5 (create-pr) + $5 (address-pr-comments) = **~$54**

The full PR target counts each step once, including the first draft of each document.
It excludes edits because the number of rounds to address reviews and open questions varies by PR.

For a task with a defined scope or no PR yet, omit the skipped brainstorming or review steps. Add the applicable rows instead of prorating $54.

## Minutes caps for the review skills

Each review skill defines its minutes caps in its frontmatter. This file explains the caps and the PR total.

Run the backfill once.

```bash
configs/agents-cli/skills/usage-audit/scripts/backfill-review-measures.py
```

- The script exits 0 only after reading every source.
  - It writes `usage-history/review-baseline.json` and preserves the oldest transcript date it first recorded.
  - For each review skill it records the 90th percentiles for developer minutes and harness minutes, plus the direct-run count.

- A nonzero exit means the script wrote no baseline. Fix the source it names and rerun the backfill.

Then read the baseline lines with `claude-usage-report.py --review-measures`, the same command `usage-audit`'s `SKILL.md` uses.

Use those lines to choose each cap manually.

- Pick a whole number of minutes from the skill's 90th percentile.

- Commit it as `cap-developer-minutes` or `cap-harness-minutes` in that skill's frontmatter, with the run count it was picked from in `cap-developer-minutes-runs` or `cap-harness-minutes-runs`.

- A skill with 0 direct runs in the backfill declares no minutes cap.

- With fewer than 10 direct runs, the report shows the run count beside the percentile. Those runs provide weaker evidence for a cap.

- Until a cap is committed, the report shows "no cap".

A saved run with no inner-leg mark counts as a direct run.

## Who reads this

Cost checks ignore the dollar amounts in this table. Both skills read `cap-usd` from skill frontmatter through `skill_caps.py`.

- **`usage-audit`** compares a day's `by_skill`/`by_skill_marginal` cost-per-load against the `cap-usd` that `skill_caps.py` returns, during Step 5.
  - It can open a new experiment when a skill's actual cost per load diverges from its cap.

- In **`audit-session`**, the S2 money shard compares the cost of each skill invocation with its cap. The S5 recommendations shard can flag a specific overage.
