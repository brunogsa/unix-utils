---
name: harness-perf-check
description: "Audit instructions, skills, shared formats and unix-utils test runtime. Run after editing CLAUDE.md, a skill or a format, or on 'performance check' or 'check budget'. Report only unless --auto."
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

Claude treats `/harness-perf-check this repo`, `... here` and `... current` as `.`.

## Budgets

[Research index](references/research.md) lists the sources for these budgets.

| Target | Budget | Rationale |
|---|---|---|
| Full unix-utils suite | Elapsed time below 125% of baseline | Compare runs on the same machine with the same number of workers. |
| CLAUDE.md non-blank lines | 260 | [Marker-convention re-derivation: [Why] pairs double lines-per-instruction; count is the real gate](references/research-claudemd-budgets.md#claudemd-length) |
| CLAUDE.md characters | 40,000 | [Floor of Claude Code's "Large CLAUDE.md" startup warning](references/research-claudemd-budgets.md#claudemd-chars) |
| CLAUDE.md `@path` imports | 0 | [Each import loads at launch but escapes every CLAUDE.md budget above](references/research-claudemd-budgets.md#claudemd-imports) |
| CLAUDE.md words per line | 32 | User preference - enforces "Prefer scannable shape" |
| Skill total count | 128 | [Maintainer-selected ceiling for first-party skills](references/research-skill-budgets.md#skill-count) |
| Skill non-blank lines | 500 | [Anthropic official best practice](references/research-skill-budgets.md#skill-size) |
| Skill words per SKILL.md | 2048 | The user chose this to match 500 lines at about 4 words per line. |
| Skill description chars | 250 | [Claude Code 2.1.86 `/skills` listing cap](references/research-skill-budgets.md#skill-description-length) |
| Skill name chars | 64 | [Anthropic frontmatter validation](references/research-skill-budgets.md#skill-name-length) |
| Bundled file words | 1024 | The user chose half a SKILL.md to limit how much each extra file adds to context. |
| Bundled file non-blank lines | 256 | The user chose this to match 1024 words at about 4 words per line. |
| Bundled file `## ` headings | At least 1 above 512 words | Headings help readers find a section without reading the whole file. `assets/flowchart.md` is exempt. |
| Density violations across all .md | 0 | Density rule (256 chars / 32 words per line) - see [check-doc-format](../check-doc-format/SKILL.md) |
| CLAUDE.md [Instruction] count | 100 | [Reserved share for always-loaded principles - deliberately tight vs. IFScale 500 ceiling](references/research-instruction-load-budgets.md#instruction-count-budgets) |
| Combined instruction load | 200 | Sum the four measured components below. Fail above 200. |
| *-standards [Instruction] total (sum across `*-standards/SKILL.md`) | 200 | [Reserved share for lazy-loaded standards skills - deliberately tight vs. IFScale 500 ceiling](references/research-instruction-load-budgets.md#instruction-count-budgets) |
| *-standards declared `instructions-budget` total | 200 | Report OVER if the total exceeds 200 or a counted skill omits its budget. |
| CRITICAL ratio per file ([Instruction] lines marked CRITICAL ÷ [Instruction] count) | 16% | [Emphasis-salience reasoning - not measured](references/research-instruction-load-budgets.md#critical-emphasis-ratio) |
| CRITICAL [Instruction] lines with no [Why] in the next 3 non-blank lines | 0 | Readers need to know why the rule takes priority. |
| [Why] lines over 128 bytes | 0 | The user chose a limit below the median [Why] length to shorten typical explanations. |
| Agent-authoring contract failures (canonical agents dir) | 0 | Every agent file must pass the [agent-authoring contract](../agent-standards/SKILL.md) |
| SKILL.md body bullets scoped to one tool (In/Under/On/For Codex or Claude Code) | 0 | [skill-standards](../skill-standards/SKILL.md) allows these bullets only when they link to `references/codex.md` or `references/claude-code.md`. |
| Cross-skill private dependencies | 0 | Callers must satisfy the public contract in [skill-standards](../skill-standards/SKILL.md). |

The checks exclude `synced/` because upstream updates replace local edits. Only authored skills count toward these budgets.

Bundled file budgets cover skill references and assets (`references/*.md`, `assets/*.md`) and all Markdown under `formats/` beside the resolved skills directory.

The density check covers those files, CLAUDE.md, every `SKILL.md` and `~/.claude/agents/*.md`.

### Instruction-density measurement (markers)

Use the [counting conventions](../instruct-why-pairs/SKILL.md) for the instruction count and CRITICAL ratio.

The combined limit counts four components once each.

- Count actual global instructions through CLAUDE.md, which links to AGENTS.md in this harness.
- Add actual instructions in shared standards, including logging and code comments. Declared budgets are a separate check.
- Add one per canonical agent Markdown file. Skip symlink aliases and generated client copies.
- Add one per authored skill unless its frontmatter sets `disable-model-invocation: true`. False and omitted values count regardless of `user-invocable`.

A model-visible standard costs one skill entry even if its rules are exempt. The following exclusions apply only to measured and declared standards subtotals. Each skill still has its own limit.

- `skill-standards`
- `agent-standards`
- `agents-md-standards`
- `doc-sections-standards`
- `slack-standards`
- `script-standards`

A CLAUDE.md or *-standards skill with zero [Instruction] markers fails the check.

Either the file lacks markers or it has no instructions and does not belong among the *-standards skills.

### Word- and line-budget overrides

The user can raise a skill’s word limit by adding `words-budget: N` to its YAML frontmatter.

```yaml
---
name: example-skill
description: "..."
words-budget: 4096
---
```

Skills such as code-standards and test-standards pair principles with inline examples and need about twice the default. An explicit field avoids a hard-coded exception list.

For `SKILL.md`, the maximum `words-budget` is 4096. We estimated 5,000 tokens to reload the skill at 0.75 words per token and rounded up to a power of two.

Higher values fail the check, which names the file and budget. Bundled file overrides have no cap.

The report shows `words=N(>budget (override; default=2048))` only when the skill exceeds its effective word budget.

Bundled files accept `words-budget:` and `lines-budget:` in their own frontmatter. The defaults are 1024 words and 256 lines. Description, name and count budgets stay global.

Double the default until the file fits, for example 1024, 2048, then 4096. Override only an exceeded limit. An unnecessary `lines-budget` suggests an exemption the file never needed.

In a `#` comment in frontmatter, explain why you could not shorten the file further. `check.py` skips comments and reads only lines with exactly two fields.

The heading check allows no override. Add `## ` headings to identify sections.

**CRITICAL: Only the user adds `words-budget` or `lines-budget`, in a SKILL.md or a bundled file. AI must never autonomously set or raise one.**

- When a file exceeds its word budget, follow the trim hierarchy below.

- AI may **propose** an override alongside the trimming alternatives. Only the user can apply one.

- The user decides whether the added complexity warrants a higher limit.

### Per-skill instructions-budget override

Only `*-standards/SKILL.md` files declare `instructions-budget: N`. Every such file needs one.

```yaml
---
name: example-standards
description: "..."
instructions-budget: 90
---
```

The per-skill limit applies alongside the cross-skill cap of 200. Exempt standards keep their per-skill limit.

Individual budgets let the user allocate more of the 200 instructions to frequently used skills such as test-standards.

The audit names each standards skill missing its budget and fails the run.

**Only the user may set or raise `instructions-budget`.**

When a skill exceeds its instruction limit, look for ways to reduce the count in this order.

1. **Move misplaced rules** to their owner. Keep marked pairs in standards entry points. Write conditional guidance in plain language in references.

2. **Merge duplicates** that say the same thing.

3. **Combine related rules** into one broader rule. Preserve the differences in nested `[Example]` bullets with snippets, tables or paired good and bad examples.

4. **Delete** the least important rules left.

Never relabel an instruction as an `[Example]` or a fact to lower the count. Readers would still have to follow the rule, but the count would miss it.

Look first for repeated rules, rules you cannot test (such as "where reasonable"), definitions and industry knowledge a Sonnet-class model already has.

Keep project-specific instructions the model needs to learn.

A bullet with no imperative verb and no action the reader could fail to take defines a term. Marking it as an instruction inflates the count.

Rewrite the definition as a directive or leave it as a fact without a marker. Explain your choice. Only removing the marker lowers the count.

## How to Run

Run the [audit script](scripts/check.py). For maintenance, see the [helper modules](scripts/) and [tests](scripts/tests/).

```bash
scripts/check.py           # user mode
scripts/check.py <path>    # repo mode
```

- Both modes audit `agents/*.md` against the canonical `~/.claude/agents` directory. The audit fails if `readlink -f` cannot resolve it.
- The script exits 0 if all budgets pass and 1 otherwise.

## Full suite

User and unix-utils audits run the entire suite once through `run-tests.py`. Measure elapsed time including the runner’s headroom check. Ordinary test runs have no time limit.

Use the actual worker count to look up [the baseline](suite-baselines.json). Report workers, seconds, baseline, limit, percentage change and verdict.

A missing or incompatible measurement, incomplete run or test failure fails the audit.

When explicitly calibrating, time one successful full run per worker count with `./run-tests.py -- -n N`. Verify how many workers actually ran. Record the machine, commit and seconds.

Keep the shared worker limits. Never update a baseline automatically.

## Report and triage

Report each measurement, limit and verdict. List the files over budget, the CRITICAL ratio for each skill and the density totals.

When prose exceeds a limit, offer to have an agent look for cuts. With approval, start `agent(subAgent=performance-check-auditor, title=Audit performance-check overages)`.

The auditor only reports. Apply only the user's picks because cuts can change intent.

**Pin performance-check-auditor to opus.** A cheaper model once combined two independent instructions and hid one from the count.

With `--auto`, run three independent auditors in parallel with separate verdict paths. Apply agreed cuts without asking. For disagreements, choose the stronger quoted reason. Explain every cut.

In both modes, use steps 1 to 4 for every file over budget. Verify the counts on scratchpad copies.

Never propose an override as a cut or relabel a directive as an `[Example]`.

### Quote both sides, never cite by line number

For every proposed merge, demotion or removal, quote both sides in full. Include each `[Instruction]`, its `[Why]` and all nested `[Example]` bullets.

Include the exact replacement text. A pointer like "merge this under :202" leaves the reader to reconstruct the change.

### Surface width, grouped least lossy first

Return 8-12 candidates. A top-3 shortlist previously required a second search.

List merges first, then conflicts, then removals. For conflicts, name the rules that disagree and which should win. Rank each group by recommendation.

Explain why you recommend each change and what the user would lose by applying it. Avoid a generic comparison with skipping the change.

Without `--auto`, the main session shows all options before asking the user to choose. Include the recommendation and a free-text option in the question.

### Trim hierarchy (preference order)

Rank candidates by usefulness before applying any item, word or length limit. Cut the least useful first, regardless of their position.

Start with the least destructive step and work down the list. For excess instructions, use the four instruction-count steps above in place of steps 1-4.

1. **Drop redundant content** such as repeated rules, decorative examples, or details already recorded elsewhere.

2. **Tighten wording** while keeping details that change a decision.

3. **Extract to `references/`** only when some runs skip the content. See "References must earn their lazy load" below.

4. **Split the skill** when no task needs both topics.
5. **Override (`words-budget` / `instructions-budget`)** only after exhausting the first four steps. AI proposes alternatives. Only the user can apply an override.

### References must earn their lazy load

Moving text to `references/<name>.md` saves context only if some runs can skip it.

Examples include a procedure for inserting helpers during a run, specialist rubrics in `quality-gate` review skills and a detailed debugging decision tree.

Keep mandatory checks, usage instructions and tables showing how to verify every output in the skill itself, or split the skill.

### Per-overage moves

- **CLAUDE.md exceeds its line or words-per-line limit**. Drop duplicate principles and combine example sub-bullets into one comma-separated line.

- **Skill exceeds its line or word limit**. Apply the trim hierarchy above.

- **Skill description exceeds 250 characters**. Put triggers first. `/skills` uses only the first 250 characters to select skills. Move long trigger lists into the body.

- **Skill name exceeds 64 characters**. Rename the skill directory with a descriptive gerund. Claude Code reads the directory name as `name`.

- **Too many skills**. Merge near duplicates or combine rarely used skills with a related skill that covers more cases.

## Why These Numbers

Cite [`references/research.md`](references/research.md) when justifying a cut. It links each budget to its source and explains how to recalculate the limit when that source changes.
