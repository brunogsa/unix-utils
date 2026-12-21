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
| Brainstorm, one phase, accepted | $5 | Either the why phase for the spec or the how phase for the plan. See the note below. |
| Spec generation (write) | $5 | After brainstorming, `spec-writer` drafts the spec from the brainstorm brief. |
| Spec generation (edit) | $2 | `spec-editor` updates the spec with accepted review findings, feedback or answers to open questions. |
| Plan generation (write) | $8 | After brainstorming, `plan-writer` drafts the plan from the spec and brief. |
| Plan generation (edit) | $3 | `plan-editor` updates the plan with accepted review findings, feedback or answers to open questions. |
| Implement | $13 | Applies with or without a spec or plan. Excludes auto-review and quality-gate. |
| Auto-review or pr-review | $8 | Either review path |
| Create-PR | $5 | Write the PR title and description. |
| Address PR comments | $5 | One pass responding to review feedback |

The PR total includes "brainstorm" twice because the `brainstorm` skill has two phases. The why-phase guides the spec. The how-phase guides the plan.

Each phase has a separate $5 target. A PR that uses both counts the $5 target twice.

## Derived: cost of one full PR

$5 (brainstorm-why) + $5 (spec write) + $5 (brainstorm-how) + $8 (plan write) + $13 (implement) + $8 (auto-review) + $5 (create-pr) + $5 (address-pr-comments) = **~$54**

The full PR target counts each step once, including the first draft of each document.
It excludes edits because the number of rounds to address reviews and open questions varies by PR.

For a task with a defined scope or no PR yet, omit skipped brainstorming or review steps. Add the applicable rows instead of taking a fraction of $54.

## Minutes caps for the review skills

Each review skill defines its minutes caps in its frontmatter. This file explains the caps and the PR total.

Run the backfill once to measure past reviews.

```bash
configs/agents-cli/skills/usage-audit/scripts/backfill-review-measures.py
```

- The script exits 0 only after reading every source.
  - It writes `usage-history/review-baseline.json` and preserves the oldest transcript date it first recorded.
  - For each review skill, it records how many times the skill ran directly and the 90th percentiles for developer minutes and harness minutes.

- A nonzero exit means the script wrote no baseline. Fix the source it names and rerun the backfill.

Then read the baseline lines with `claude-usage-report.py --review-measures`, the same command `usage-audit`'s `SKILL.md` uses.

Use those lines to choose each cap manually.

- Pick a whole number of minutes from the skill's 90th percentile.

- Commit the cap as `cap-developer-minutes` or `cap-harness-minutes` in the skill's frontmatter. Include the number of runs behind it in `cap-developer-minutes-runs` or `cap-harness-minutes-runs`, respectively.

- If the backfill found 0 direct runs for a skill, leave its minutes cap unset.

- With fewer than 10 direct runs, the report shows the run count beside the percentile. Those runs provide weaker evidence for a cap.

- Until a cap is committed, the report shows "no cap".

A saved run counts as direct unless an inner-leg mark shows that it ran inside another review.

## Who reads this

Cost checks ignore the dollar amounts in this table. Both skills read `cap-usd` from skill frontmatter through `skill_caps.py`.

- In Step 5, **`usage-audit`** compares the day's cost per load in `by_skill`/`by_skill_marginal` with the `cap-usd` that `skill_caps.py` returns.
  - It can open a new experiment when a skill's actual cost per load diverges from its cap.

- In **`audit-session`**, the S2 cost analysis compares each skill run's cost with its cap. The S5 recommendations can identify a specific run that exceeded its cap.
