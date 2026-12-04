---
name: harness-perf-check
description: "Audit CLAUDE.md and skills against research-backed performance budgets. USE PROACTIVELY after editing CLAUDE.md or any SKILL.md to catch drift. Trigger on 'performance check' / 'check budget'. Report-only unless --auto."
---

# Harness performance check

Report instruction and skill budgets. Apply cuts only with `--auto`.

## Usage

```
/harness-perf-check           # user: ~/.claude/CLAUDE.md + ~/.claude/skills/
/harness-perf-check <path>    # repo: <path>/CLAUDE.md + <path>/.claude/skills/
/harness-perf-check .         # repo: current working directory
/harness-perf-check --auto    # AI judges apply the cuts
```

Examples:
- `/harness-perf-check this repo` / `... here` / `... current` - Claude resolves these to `.`

## Budgets

[Research index](references/research.md) lists the sources for these budgets.

| Target | Budget | Rationale |
|---|---|---|
| CLAUDE.md non-blank lines | 260 | [Marker-convention re-derivation: [Why] pairs double lines-per-instruction; count is the real gate](references/research-claudemd-budgets.md#claudemd-length) |
| CLAUDE.md characters | 40,000 | [Floor of Claude Code's "Large CLAUDE.md" startup warning](references/research-claudemd-budgets.md#claudemd-chars) |
| CLAUDE.md `@path` imports | 0 | [Each import loads at launch but escapes every CLAUDE.md budget above](references/research-claudemd-budgets.md#claudemd-imports) |
| CLAUDE.md words per line | 32 | User preference - enforces "Prefer scannable shape" |
| Skill total count | 128 | [Maintainer-selected ceiling for first-party skills](references/research-skill-budgets.md#skill-count) |
| Skill non-blank lines | 500 | [Anthropic official best practice](references/research-skill-budgets.md#skill-size) |
| Skill words per SKILL.md | 2048 | User preference - co-binds with 500 lines at ~4 words/line |
| Skill description chars | 250 | [Claude Code 2.1.86 `/skills` listing cap](references/research-skill-budgets.md#skill-description-length) |
| Skill name chars | 64 | [Anthropic frontmatter validation](references/research-skill-budgets.md#skill-name-length) |
| Bundled file words (`references/*.md`, `assets/*.md`) | 1024 | User preference - half a SKILL.md, so one lazy load stays cheap |
| Bundled file non-blank lines | 256 | User preference - co-binds with 1024 words at ~4 words/line |
| Bundled file `## ` headings | 1 past 512 words | Landmarks so a partial read finds its section; `assets/flowchart.md` exempt |
| Density violations across all .md | 0 | Density rule (256 chars / 32 words per line) - see [check-doc-format](../check-doc-format/SKILL.md) |
| CLAUDE.md [Instruction] count | 100 | [Reserved share for always-loaded principles - deliberately tight vs. IFScale 500 ceiling](references/research-instruction-load-budgets.md#instruction-count-budgets) |
| *-standards [Instruction] total (sum across `*-standards/SKILL.md`) | 200 | [Reserved share for lazy-loaded standards skills - deliberately tight vs. IFScale 500 ceiling](references/research-instruction-load-budgets.md#instruction-count-budgets) |
| *-standards declared `instructions-budget` total | 200 | OVER past 200, or when a counted skill declares none |
| CRITICAL ratio per file ([Instruction] lines marked CRITICAL ÷ [Instruction] count) | 16% | [Emphasis-salience reasoning - not measured](references/research-instruction-load-budgets.md#critical-emphasis-ratio) |
| CRITICAL [Instruction] lines with no [Why] in the next 3 non-blank lines | 0 | A tiebreaker with no stated rationale can't be weighed against the rule it overrides |
| [Why] lines over 128 bytes | 0 | User preference - below the median [Why] length, so it binds typical rationale |
| Agent-authoring contract failures (canonical agents dir) | 0 | Every agent file must pass the [agent-authoring contract](../agent-standards/SKILL.md) |
| SKILL.md body bullets scoped to one tool (In/Under/On/For Codex or Claude Code) | 0 | [skill-standards](../skill-standards/SKILL.md) keeps the body tool-neutral; a bullet linking `references/codex.md` or `references/claude-code.md` is the allowed pointer |
| Cross-skill private dependencies | 0 | Callers must satisfy the public contract in [skill-standards](../skill-standards/SKILL.md). |

`synced/` is excluded from every check above: upstream reverts local edits there, so these budgets govern only authored skills.

Density covers CLAUDE.md, every `SKILL.md`, `references/*.md`, `assets/*.md` and `~/.claude/agents/*.md`, with per-file counts in the report.

### Instruction-density measurement (markers)

The cross-file [Instruction] sum and CRITICAL ratio depend on the marker convention defined in `~/.claude/CLAUDE.md` → "Counting conventions". The script counts [Instruction] markers via `grep`/`awk` in milliseconds - no LLM judgment.

Six specialized skills use individual budgets outside the shared 200-instruction totals.
These are `skill-standards`, `agent-standards`, `agents-md-standards`, `glossary-standards`, `plan-authoring-standards`, and `spec-authoring-standards`.

A CLAUDE.md or *-standards skill with zero [Instruction] markers fails the check.

It is either unmigrated to the marker convention, or carries no instruction and shouldn't be a *-standards skill.

### Word- and line-budget overrides

A skill can opt in to a higher word budget by adding `words-budget: N` to its YAML frontmatter:

```yaml
---
name: example-skill
description: "..."
words-budget: 4096
---
```

Why: skills pairing principles with inline examples (code-standards, test-standards) need ~2× the default; an opt-in field beats a hard-coded exception list.

A `SKILL.md`'s `words-budget` is capped at 4096 (5,000 re-attach tokens x 0.75 words per token, rounded up to a power of two); a higher value fails, naming the file and budget. `references/` and `assets/` overrides are uncapped.

The report stays quiet about an override unless the skill exceeds its effective word budget, then annotates the line `words=N(>budget (override; default=2048))`.

`references/*.md` and `assets/*.md` take the same keys in their own frontmatter: `words-budget:` against 1024, `lines-budget:` against 256. Description, name, and count budgets stay global.

Double from the default until the file fits (1024 → 2048 → 4096), setting only the key actually over; an unneeded `lines-budget` misreads as a real exemption.

A `#` comment line inside the frontmatter is skipped (`check.py` reads only a line of exactly two fields); use one to record why the file resisted trimming.

The heading gate takes no override; the fix is always `## ` landmarks.

**CRITICAL: Only the user adds `words-budget` or `lines-budget`, in a SKILL.md or a bundled file. AI must never autonomously set or raise one.**

- AI's job on a word-budget overflow is to trim, per the trim hierarchy below.

- AI may **propose** an override as one of several alternatives surfaced to the user, but never apply it silently. Cite the trim alternatives alongside it so the user picks deliberately.

- Why: an override is a trade-off the user owns; applying it unilaterally hides complexity behind a config knob.

### Per-skill instructions-budget override

A `*-standards` skill **must** declare `instructions-budget: N`; any other skill **may** opt in:

```yaml
---
name: example-standards
description: "..."
instructions-budget: 90
---
```

The override is enforced **in addition to** the cross-skill `*-standards` total cap (200) - or **instead of** it for a skill that total exempts - allocating the 200 on purpose, e.g. test-standards over doc-standards since testing fires more often.

A non-`*-standards` skill without it is outside the standards subtotal and has no per-skill instruction budget - an exempt one is ungated entirely. A `*-standards` skill without it fails the run, naming the skill.

**Same user-only rule applies**: AI must not set or raise `instructions-budget`.

On an instruction-count overflow, walk four moves in order, collecting candidates from each:

1. **Proper file** - move a rule that belongs in another skill, a `references/` file, or a repo CLAUDE.md there; never copy it.

2. **Lossless merge** - two rules saying the same thing become one.

3. **Generalizing merge** - several rules become one more generic rule; keep the lost nuance as real `[Example]` children (snippet, table, bad/good contrast).

4. **Delete** the least important rules left.

Never re-mark a directive as an `[Example]` or fact note to drop the count - the rule still binds, now uncounted.

Rank deletions first on: a rule redundant with one living elsewhere; an unenforceable one (no obedience test - an unbounded qualifier like "where reasonable"); a definition rather than a directive; or standard industry knowledge a Sonnet-class model already carries, not project-specific machinery that has to be taught.

A bullet with no imperative verb and no action a reader could fail to take is a definition, not an instruction - it spends a budget slot enforcing nothing.

Fix it by rewriting it as a directive, or by demoting it to an unmarked fact note, which is not re-marking since it never was a directive. Only the demotion drops the count, so say which one was applied.

## How to Run

Invoke the bundled script:

```bash
scripts/check.py           # user mode
scripts/check.py <path>    # repo mode
```

- Both modes also audit `agents/*.md` against the canonical `~/.claude/agents` dir (resolved via `readlink -f`), hard-failing if unresolvable.
- Exit code is 0 when all budgets are met, 1 otherwise.

## What the Report Looks Like

A status table, one `Measured | Budget | OK`-or-`OVER` row per budget, then a section per failing budget naming the offenders, plus a per-skill CRITICAL-ratio table and the density total.

## Who Triages

- Fixes need judgment: which rule to merge, prune, split or move.
- Blind consolidation damages intent, so by default the user triages.
- `--auto` replaces that triage with 3 independent judges, below.

### Offer to run the audit on an opus subagent

The subagent stays report-only.

When the report shows overages, end it with an offer: delegate the **candidate hunt**.

On the user's go-ahead, main spawns `agent(subAgent=performance-check-auditor, title=Audit performance-check overages)`, which returns a ranked menu:

- Walk trim-hierarchy steps 1-4 over every offending file, collecting candidates rather than stopping at the first that clears the overage.

- Verify each candidate's arithmetic on a scratchpad copy - the script measures, the auditor proposes, neither edits the source.

- Never the override step (`words-budget`/`instructions-budget`) - that's a budget trade-off the user owns, not a trim.

**`performance-check-auditor` is pinned to opus, never a cheaper tier.** Delegation moves the *reading* off main, not the judgment.

A sonnet run merged two separately-violable instructions with an "and": the count drops, the hidden-instruction defect ships.

By default the user judges the menu and main applies only their picks.

- Why: every cut loses rule text, so that judgment is the user's.

With `--auto`, main runs 3 `performance-check-auditor` judges in parallel, each with its own verdict path, applies the cuts unasked - agreement wins, a split goes to the stronger quoted reason - and reports each cut and why.

- Why: the user need not explain or review the judgment each run; three independent judges stand in for that review.

Both modes keep the trim order and never re-mark a directive as an `[Example]`.

### Quote both sides, never cite by line number

A merge, demotion, or removal proposal spells out the full `[Instruction]`, its `[Why]`, and any `[Example]` children on both sides, plus the exact replacement text - never a bare pointer like "merge this under :202", already rejected as unreadable.

### Surface width, grouped least lossy first

Return 8-12 candidates, never a pre-filtered top-3, which had to be re-run wider.

Group them merges first, then conflicts - two rules that disagree, and which one should win - then removals, each group ranked by recommendation.

Give each entry why you suggest it, and what the user misses if they apply it - not a do-vs-skip trade-off.

Without `--auto`, main prints the menu first; the pick question comes after it, carrying the recommendation plus a free-text option.

### Trim hierarchy (preference order)

Apply in order, top to bottom. Each step is cheaper / less destructive than the next. On an instruction-count overage, steps 1-4 are the four instruction-count moves above.

1. **Drop redundant content** - repeated rules, decorative examples, or details already recorded elsewhere.

2. **Tighten wording** - keep details that change a decision.

3. **Extract to `references/`** - **only genuinely lazy-loadable content**, else the savings are fake (see "References must earn their lazy load" below).

4. **Split the skill** - when the body covers two concerns that don't co-fire.
5. **Override (`words-budget` / `instructions-budget`)** - **user's call only, after the four steps above are exhausted**. AI proposes alternatives; never applies silently.

### References must earn their lazy load

Extraction to `references/<name>.md` saves only content **conditionally loaded** - on a trigger that misses some invocations.

Earns it: a mid-flight helper-insertion procedure, the specialist review rubrics in `quality-gate`'s review skills, a debug deep-dive tree.

Doesn't earn it (keep inline or split the skill): gate procedures, "how to use this skill" content, a verification matrix every output needs.

### Per-overage moves

- **Lines or words per line over in CLAUDE.md**: drop duplicate principles; collapse multi-example sub-bullets into one comma-separated line.

- **Skill lines or words over**: apply the trim hierarchy above.

- **Skill description over 250 chars**: front-load triggers within the first 250, since only those route the `/skills` listing; move long trigger-phrase enumerations into the body.

- **Skill name over 64 chars**: rename the skill directory (what Claude Code reads as `name`), keeping the replacement descriptive in gerund form.

- **Skill count over**: merge near-duplicate skills or fold rarely-used ones into a broader sibling.

## Why These Numbers

See [`references/research.md`](references/research.md) for the citation backing each budget value - cite it when justifying a cut - and how to re-derive one when a source changes.
