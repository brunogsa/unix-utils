# Per-Skill Cost Targets

The rationale behind each per-skill-invocation dollar ceiling. This table is rationale only: `usage-audit` and `audit-session` read each ceiling as `cap-usd` from the skill's frontmatter through `skill_caps.py`, so editing a row here changes no check - see "Who reads this" below.

## Where these numbers come from

Set by the user on 2026-08-16, sizing a $1,000/month work budget (~$50/weekday over 22 weekdays) against a measured baseline of $78.05 median / $127.51 mean per work day.

That baseline ran main mostly on Opus. The targets below assume the policy adopted the same day - **sonnet as the main-session default, opus only as the `/advisor` model, never elsewhere**.

An opus-run invocation will not land inside most of these ceilings.

These are **list-price targets**, same caveat as everywhere else in `usage-history/`: this is a Max 20x flat-fee subscription, so a ceiling here is a spend-shape goal, not a real per-invocation bill.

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

**Why "brainstorm" appears twice in the PR roll-up below**: the `brainstorm` skill runs two phases - a why-phase that produces the spec direction, a how-phase that produces the plan direction.

Each phase is its own $5 target, not one $5 target charged once. A PR that brainstorms both phases pays the brainstorm line twice.

## Derived: cost of one full PR

$5 (brainstorm-why) + $5 (spec write) + $5 (brainstorm-how) + $8 (plan write) + $13 (implement) + $8 (auto-review) + $5 (create-pr) + $5 (address-pr-comments) = **~$54**

This is the composite ceiling for one PR that runs the full spec-through-review pipeline. It counts each doc's write once - the edit rows above aren't in the sum because a PR's review/open-question edit rounds vary in count, unlike the other line items, which run exactly once per PR.

A task that skips brainstorm (already scoped) or skips review (no PR yet) targets a smaller subset of the table above, not a fraction of $54.

## Minutes caps for the review skills

The caps land in each review skill's frontmatter, not in this file, because this file keeps only the rationale and the PR roll-up.

Run the backfill once:

```bash
configs/ai-docs/agents-cli/skills/usage-audit/scripts/backfill-review-measures.py
```

- It exits 0 only when every source was read.
  - It then writes `usage-history/review-baseline.json`: the oldest transcript's date (written once, then kept) and, per review skill, the 90th-percentile developer minutes, the 90th-percentile harness minutes and the direct-run count.

- A non-zero exit writes no baseline: fix the source it names and run it again.

Then read the baseline lines with `claude-usage-report.py --review-measures`, the same command `usage-audit`'s `SKILL.md` uses.

Pick each cap by hand from those lines:

- Pick a whole number of minutes from the skill's 90th percentile.

- Commit it as `cap-developer-minutes` or `cap-harness-minutes` in that skill's frontmatter, with the run count it was picked from in `cap-developer-minutes-runs` or `cap-harness-minutes-runs`.

- A skill with 0 direct runs in the backfill declares no minutes cap.

- With fewer than 10 direct runs, the report shows the run count beside the percentile; a cap picked from so few runs is weaker evidence.

- Until a cap is committed, the report shows "no cap".

A saved run with no inner-leg mark counts as a direct run.

## Who reads this

This file is rationale only: no money check reads a dollar row here. Both skills read `cap-usd` from skill frontmatter through `skill_caps.py`.

- **`usage-audit`** compares a day's `by_skill`/`by_skill_marginal` cost-per-load against the `cap-usd` that `skill_caps.py` returns, during Step 5.
  - It can open a new experiment when a skill's actual cost per load diverges from its cap.

- **`audit-session`**'s S2 (money) shard does the same for the audited session's per-skill-invocation spend, and S5 (recommendations) can flag a specific invocation that ran over.

A cap changes in the skill's frontmatter; a row here changes only the rationale.
