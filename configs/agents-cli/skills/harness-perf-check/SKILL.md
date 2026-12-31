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

See [research](references/research.md) for evidence and policy. Count limits are inclusive.

| Target | Budget | Rationale |
|---|---|---|
| Full unix-utils suite | Below 125% of baseline | Match machine and worker count. |
| Staged hook | Each check under 4s in both modes. Parallel hook at most 4s. | Personal and unix-utils audits time single-core and parallel runs on staged Python, Bash and Markdown fixtures. |
| CLAUDE.md non-blank lines | 260 | [Marker-convention re-derivation: [Why] pairs double lines-per-instruction; count is the real gate](references/research-claudemd-budgets.md#claudemd-length) |
| CLAUDE.md characters | 40,000 | [Floor of Claude Code's "Large CLAUDE.md" startup warning](references/research-claudemd-budgets.md#claudemd-chars) |
| CLAUDE.md `@path` imports | 0 | [Each import loads at launch but escapes every CLAUDE.md budget above](references/research-claudemd-budgets.md#claudemd-imports) |
| CLAUDE.md words per line | 32 | User preference - enforces "Prefer scannable shape" |
| Skill total count | 128 | [Maintainer-selected ceiling for first-party skills](references/research-skill-budgets.md#skill-count) |
| Skill non-blank lines | 500 | [Anthropic official best practice](references/research-skill-budgets.md#skill-size) |
| Skill words per SKILL.md | 2048 | User preference for roughly 4 words per line across 500 lines. |
| Skill description chars | 250 | [Claude Code 2.1.86 `/skills` listing cap](references/research-skill-budgets.md#skill-description-length) |
| Skill name chars | 64 | [Anthropic frontmatter validation](references/research-skill-budgets.md#skill-name-length) |
| Bundled file words | 1024 | User preference for half a SKILL.md per file to limit context. |
| Bundled file non-blank lines | 256 | User preference for 4 words per line across 1024 words. |
| Bundled file `## ` headings | At least 1 above 512 words | Headings help readers find a section without reading the whole file. `assets/flowchart.md` is exempt. |
| Density violations across all .md | 0 | Density rule (256 chars / 32 words per line) - see [check-doc-format](../check-doc-format/SKILL.md) |
| Global instructions | 64 | Count marked rules in CLAUDE.md once, including through symlinks. |
| Common instructions | 200 | Include marked rules in manual standards. |
| Common declared budgets | 200 | Check the sum of `instructions-budget` values separately. |
| Canonical roles | 31 | Count roles once across clients, including both built-in overrides. Skip aliases and generated copies. |
| Discoverable skills | 90 | Count personal skills the model can select. |
| Authored principles | 16 | Count each authored `principle-*` skill once. Skip its prose. |
| [Instruction Load](references/research-instruction-load-budgets.md#instruction-count-budgets) | 512 | Add global instructions, measured common instructions, canonical roles and discoverable skills. Target 256. |
| CRITICAL ratio per file ([Instruction] lines marked CRITICAL ÷ [Instruction] count) | 16% | [Emphasis-salience reasoning - not measured](references/research-instruction-load-budgets.md#critical-emphasis-ratio) |
| CRITICAL [Instruction] lines with no [Why] in the next 3 non-blank lines | 0 | Readers need to know why the rule takes priority. |
| [Why] lines over 128 bytes | 0 | The user chose a limit below the median [Why] length to shorten typical explanations. |
| Agent-authoring contract failures (canonical agents dir) | 0 | Every agent file must pass the [agent-authoring contract](../agent-standards/SKILL.md) |
| SKILL.md body bullets scoped to one tool (In/Under/On/For Codex or Claude Code) | 0 | [skill-standards](../skill-standards/SKILL.md) allows these bullets only when they link to `references/codex.md` or `references/claude-code.md`. |
| Cross-skill private dependencies | 0 | Callers must satisfy the public contract in [skill-standards](../skill-standards/SKILL.md). |

Count only authored skills. Upstream updates overwrite `synced/`, so exclude it.

Bundled file budgets cover skill references and assets (`references/*.md`, `assets/*.md`) and all Markdown under `formats/` beside the resolved skills directory.

The density check covers those files, CLAUDE.md, every `SKILL.md` and canonical agent Markdown files.

### Counting rules and entries

Follow the [counting conventions](../instruct-why-pairs/SKILL.md) for markers and CRITICAL ratios. Global guidance and every standard need at least one marked instruction.

Use Claude metadata. Count eligible skills even with `user-invocable: false`. Exclude skills with `disable-model-invocation: true` from discovery.

Include manual skills in authored skill counts, size checks and resource checks. Count each independent entry once.

Classify each `*-standards` skill by the name before its suffix. An unclassified standard fails the audit.

| Group | Standards |
|---|---|
| Common | code, test. Target 32 each. |
| Common | code-comment, commit, doc, logging, proof, task. Target 8 each. |
| Common | debug |
| Separate | agent, agents-md, doc-sections, script, skill, hook, reviewer, slack |

Each standard's individual cap is the `instructions-budget` in its own frontmatter. No other file duplicates it.

Exclude separate standards from both common totals. Discovery still counts eligible entries in both groups.

### Word- and line-budget overrides

Only the user can add or raise `words-budget` and `lines-budget` in YAML frontmatter. The `words-budget` ceiling is 4096 words. Only `implement` can temporarily declare up to 8192 words.

The 4096-word ceiling rounds up 5,000 tokens at 0.75 words per token to allow room for inline examples.

```yaml
---
name: example-skill
description: "..."
words-budget: 4096
---
```

The report shows `words=N(>budget (override; default=2048))` only when the skill exceeds its effective word budget.

Bundled files allow any word or line limit. Heading, description, name and count limits stay fixed.

If you propose an override, include trimming options. Double the default until the file fits. Override only exceeded limits.

Explain in a `#` frontmatter comment why further cuts would lose information. `check.py` skips comments and reads only lines with exactly two fields.

### Per-skill instruction budgets

Only `*-standards/SKILL.md` files declare `instructions-budget`. Each needs a positive value. Only the user can set or raise it.

Check each rule count against its declaration. The declared values of the common standards must not exceed the common limit in total.

```yaml
---
name: proof-standards
description: "..."
instructions-budget: 7
---
```

With this declaration, 8 rules exceed the budget.

Reduce excess instructions in this order.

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

- In a unix-utils checkout, audit its own `configs/agents-cli/agents/*.md`. Otherwise use the canonical `~/.claude/agents` directory.

- Personal and unix-utils audits require complete inventories. Unrelated projects can lack global guidance and roles.
- The script exits 0 if all budgets pass and 1 otherwise.

## Full suite

User and unix-utils audits run the entire suite once through `run-tests.py`. Measure elapsed time including the runner’s headroom check. Ordinary test runs have no time limit.

Compare unrounded elapsed time against [the baseline](suite-baselines.json) for the same machine and actual worker count, 1 through 11. Equality at 125% fails.

Report workers, seconds, baseline, limit, percentage change and verdict. Invalid or missing baselines, unverified runs and failed or incomplete tests fail the audit.

When explicitly calibrating, time one successful full run per worker count with `~/unix-utils/configs/agents-cli/run-tests.py -- -n N`. Verify how many workers actually ran. Record the machine, commit and seconds.

Keep the shared worker limits. Never update a baseline automatically.

## Report and triage

Report names, counts, limits, differences and each failure. Include CRITICAL ratios and density totals. Never substitute zero for missing data.

Fail missing, empty, partial, malformed, skipped, weakened or redefined measurements by name. Require independent verification of any measurement change.

Adoption can continue with reported overages. Final sign-off requires every check to pass. Never reset budgets or demote entries automatically to clear an overage.

When prose exceeds a limit, offer to have an agent look for cuts. With approval, start `agent(subAgent=performance-check-auditor, title=Audit performance-check overages)`.

The auditor only reports. Apply only the user's picks because cuts can change intent.

**Pin performance-check-auditor to opus.** A cheaper model once combined two independent instructions and hid one from the count.

With `--auto`, give three independent auditors the [reviewer standards](../reviewer-standards/SKILL.md) for judging proposed cuts. Run them in parallel with separate verdict paths. Apply agreed cuts without asking. For disagreements, choose the stronger quoted reason. Explain every cut.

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
