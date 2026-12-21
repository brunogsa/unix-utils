---
name: harness-perf-check
description: "Audit instructions, skills and unix-utils test runtime. Run after editing CLAUDE.md or a skill, or on 'performance check' or 'check budget'. Report only unless --auto."
---

# Harness performance check

Apply prose cuts only with `--auto`.

## Usage

```
/harness-perf-check           # user: ~/.claude/CLAUDE.md + ~/.claude/skills/
/harness-perf-check <path>    # repo: <path>/CLAUDE.md + <path>/.claude/skills/
/harness-perf-check .         # repo: current working directory
/harness-perf-check --auto    # AI judges apply the cuts
```

Claude resolves `/harness-perf-check this repo`, `... here` and `... current` to `.`.

## Budgets

[Research index](references/research.md) lists the sources for these budgets.

| Target | Budget | Rationale |
|---|---|---|
| Full unix-utils suite | Wall time below 125% of baseline | Compare runs on the same machine with the same number of workers. |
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

The checks exclude `synced/` because upstream updates replace local edits. Only authored skills count toward these budgets.

Density covers CLAUDE.md, every `SKILL.md`, `references/*.md`, `assets/*.md` and `~/.claude/agents/*.md`, with per-file counts in the report.

### Instruction-density measurement (markers)

The instruction count and CRITICAL ratio follow [counting conventions](../instruct-why-pairs/SKILL.md#counting-conventions).

Seven specialized skills use individual budgets outside the shared 200-instruction totals: `skill-standards`, `agent-standards`, `agents-md-standards`, `doc-sections-standards`, `plan-standards`, `spec-standards`, and `slack-standards`.

A CLAUDE.md or *-standards skill with zero [Instruction] markers fails the check.

Either the file lacks markers or it has no instructions and does not belong among the *-standards skills.

### Word- and line-budget overrides

A skill can opt in to a higher word budget by adding `words-budget: N` to its YAML frontmatter:

```yaml
---
name: example-skill
description: "..."
words-budget: 4096
---
```

Skills such as code-standards and test-standards pair principles with inline examples and need about twice the default. An explicit field avoids a hard-coded exception list.

The `SKILL.md` cap for `words-budget` is 4096, based on 5,000 re-attach tokens at 0.75 words per token rounded up to a power of two.

Higher values fail the check, which names the file and budget. `references/` and `assets/` overrides have no cap.

The report mentions an override only when the skill exceeds its effective word budget, annotating the line `words=N(>budget (override; default=2048))`.

`references/*.md` and `assets/*.md` take the same keys in their own frontmatter: `words-budget:` against 1024, `lines-budget:` against 256. Description, name, and count budgets stay global.

Double the default until the file fits, for example 1024, 2048, then 4096. Override only an exceeded limit. An unnecessary `lines-budget` suggests an exemption the file never needed.

Use a `#` comment in frontmatter to explain why the file resisted trimming. `check.py` skips comments and reads only lines with exactly two fields.

The heading check allows no override. Add `## ` headings to identify sections.

**CRITICAL: Only the user adds `words-budget` or `lines-budget`, in a SKILL.md or a bundled file. AI must never autonomously set or raise one.**

- When a file exceeds its word budget, follow the trim hierarchy below.

- AI may **propose** an override alongside the trimming alternatives. Only the user can apply one.

- The user decides whether the added complexity warrants a higher limit.

### Per-skill instructions-budget override

Each `*-standards` skill **must** declare `instructions-budget: N`. Other skills **may** opt in.

```yaml
---
name: example-standards
description: "..."
instructions-budget: 90
---
```

The per-skill limit applies alongside the cross-skill cap of 200. Exempt skills use only the per-skill limit.

Individual budgets let the user allocate more of the 200 instructions to frequently used skills such as test-standards.

Outside `*-standards`, skills without a declared limit count toward neither budget. A `*-standards` skill with no declared limit fails the run, which names the skill.

**Only the user may set or raise `instructions-budget`.**

When the instruction count exceeds its limit, collect candidates in this order.

1. **Proper file**. Move each misplaced rule to the skill, `references/` file, or repo CLAUDE.md where it belongs. Never copy it.

2. **Lossless merge**. Combine two rules that say the same thing.

3. **Generalizing merge**. Combine related rules into one broader rule. Preserve the distinctions in `[Example]` children using snippets, tables, or bad and good examples.

4. **Delete** the least important rules left.

Never re-mark a directive as an `[Example]` or fact note to lower the count. The rule would still bind without counting toward the limit.

Prioritize rules repeated elsewhere, rules without an obedience test such as "where reasonable", definitions, and industry knowledge a Sonnet-class model already has.

Keep project-specific instructions the model needs to learn.

A bullet with no imperative verb and no action the reader could fail to take defines a term. Marking it as an instruction inflates the count.

Rewrite the definition as a directive or demote it to an unmarked fact note. Say which you chose. Only demotion lowers the count.

## How to Run

Invoke the bundled script:

```bash
scripts/check.py           # user mode
scripts/check.py <path>    # repo mode
```

- Both modes also audit `agents/*.md` against the canonical `~/.claude/agents` dir (resolved via `readlink -f`), hard-failing if unresolvable.
- Exit code is 0 when all budgets are met, 1 otherwise.

## Full suite

User and unix-utils audits run the entire suite once through `run-tests.py`. The clock covers the runner, including its headroom check. Ordinary test runs have no time limit.

Use the actual worker count to look up [the baseline](suite-baselines.json). Report workers, seconds, baseline, limit, percentage change and verdict.

A missing or incompatible measurement, incomplete run or test failure fails the audit.

For an explicit calibration, time one successful full run per count with `./run-tests.py -- -n N`. Verify the actual allocation and record the machine, commit and seconds.

Keep the shared worker limits. Never update a baseline automatically.

## Report and triage

Report each measurement, limit and verdict, then list offenders, per-skill CRITICAL ratios and density totals.

For prose overages, offer to delegate the candidate search. With approval, spawn `agent(subAgent=performance-check-auditor, title=Audit performance-check overages)`.

The auditor only reports. Apply only the user's picks because cuts can change intent.

**Pin performance-check-auditor to opus.** A cheaper model once combined two independent instructions and hid one from the count.

With `--auto`, run three independent auditors in parallel with separate verdict paths. Apply agreed cuts without asking. Resolve splits by the stronger quoted reason. Report each cut and why.

In both modes, collect candidates across all offending files through steps 1 to 4. Verify the arithmetic on scratchpad copies.

Never propose an override as a cut or relabel a directive as an `[Example]`.

### Quote both sides, never cite by line number

For each proposed merge, demotion or removal, quote the full `[Instruction]`, its `[Why]` and any `[Example]` children on both sides.

Include the exact replacement text. A pointer like "merge this under :202" leaves the reader to reconstruct the change.

### Surface width, grouped least lossy first

Return 8-12 candidates. A top-3 shortlist previously required a second search.

List merges first, then conflicts, then removals. For conflicts, name the rules that disagree and which should win. Rank each group by recommendation.

Explain why you recommend each change and what the user would lose by applying it. Avoid a generic comparison with skipping the change.

Without `--auto`, main prints the menu before asking the user to choose. Include the recommendation and a free-text option in the question.

### Trim hierarchy (preference order)

Before applying an item, word or length limit, rank candidates by usefulness. Cut the least useful first, regardless of where they appear.

Apply top to bottom, each step less destructive than the next. On an instruction-count overage, steps 1-4 are the four instruction-count moves above.

1. **Drop redundant content** such as repeated rules, decorative examples, or details already recorded elsewhere.

2. **Tighten wording** while keeping details that change a decision.

3. **Extract to `references/`** only when some runs skip the content. See "References must earn their lazy load" below.

4. **Split the skill** when its two concerns never occur together.
5. **Override (`words-budget` / `instructions-budget`)** only after exhausting the first four steps. AI proposes alternatives. Only the user can apply an override.

### References must earn their lazy load

Moving text to `references/<name>.md` saves context only if some runs can skip it.

Examples include a procedure for inserting helpers during a run, specialist rubrics in `quality-gate` review skills and a detailed debugging decision tree.

Keep mandatory checks, "how to use this skill" content and verification matrices for every output inline, or split the skill.

### Per-overage moves

- **Lines or words per line over in CLAUDE.md**: drop duplicate principles; collapse multi-example sub-bullets into one comma-separated line.

- **Skill lines or words over**: apply the trim hierarchy above.

- **Skill description over 250 chars**: front-load triggers within the first 250, since only those route the `/skills` listing; move long trigger-phrase enumerations into the body.

- **Skill name over 64 chars**: rename the skill directory (what Claude Code reads as `name`), keeping the replacement descriptive in gerund form.

- **Skill count over**: merge near-duplicate skills or fold rare ones into a broader sibling.

## Why These Numbers

Cite [`references/research.md`](references/research.md) when justifying a cut. It links each budget to its source and explains how to recalculate the limit when that source changes.
