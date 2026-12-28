---
name: harness-consistency-check
description: "Audit AGENTS.md and skills for contradictions, hidden constraints, and stale references. Trigger on 'consistency check'. Report-only by default. With --auto, apply verified edits a fresh-eyes judge approves."
---

## Usage

```
/harness-consistency-check           # user ~/.claude CLAUDE.md and skills by default
/harness-consistency-check <path>
/harness-consistency-check skill X   # accepts natural language
/harness-consistency-check --auto [scope]
```

# Harness consistency check

Strip `--auto` before scoping. Main saves both waves together under [shared dispatch](../dispatch-and-verify-agents/SKILL.md) and [reviewer standards](../reviewer-standards/SKILL.md). Use `single` by default and `automatic` with authorized `--auto`.

## Modes (main vs shard-orchestrator vs ensemble child)

Split files into shards that fit context. Merge three independent parallel samples per shard.

| Role | Trigger | Behavior |
|---|---|---|
| **Main** | Default top-level call | Start up to 4 shard-orchestrators at once in wave 1. Review overlapping pairs in wave 2. Merge all summaries (digests) into the report. |
| **Shard-orchestrator** | Main starts one per shard per wave | Start 3 `consistency-ensemble-child` agents, deduplicate findings and return the prescribed digest. |
| **Ensemble child** | `consistency-shard-orchestrator` | Follow §Lifecycle only on the assigned shard. Return the raw report with `[KEY]` tags. |

**CRITICAL: Each ensemble child reviews the files itself. It may only request a read-only custom-advisor consultation allowed by the global advisor policy.**

**CRITICAL: Start unscoped audits with every shard in the manifest. Never reduce coverage, select a sample or stop early because of cost.**

**For explicit scope, accept multiple skills together. Dispatch only matching skills or paths.** Filter the [manifest](scripts/gen-shard-manifest.py) at dispatch.

**Check dispatch permissions first.** Run up to four orchestrators concurrently. Refill freed slots. Only authorized orchestrators launch their three isolated children in one message.

**Use each agent’s configured model.** Main starts [consistency-shard-orchestrator](../../agents/consistency-shard-orchestrator.md), which starts [consistency-ensemble-child](../../agents/consistency-ensemble-child.md).

**Main passes each shard’s file list unchanged** through its shard-orchestrator to all 3 children. Never send the full collection.

### Two-wave flow

**Wave 1. Shard and sample.**

1. Run `gen-shard-manifest.py [path]` for one `[SHARD] <slug>` block per skill directory and a separate `claude-md` shard. Apply scope at dispatch.

   - Run the [resource check](scripts/check-resource-links.py) once per round for the selected skills. Use `python3 scripts/check-resource-links.py <skills-root> [skill-name ...]` from this skill’s directory.

   - Pass the manifest’s skills directory and all selected skill slugs, even in full audits. Exclude `claude-md`. Skip only when auditing `claude-md` alone.

   - Every check covers all shared formats beside the resolved skills directory. Include format findings even for one skill.

   - On exit 1, cite each finding as blocking #6a. Exit 2 or missing output marks the audit incomplete and blocks automatic edits.

2. Dispatch one `consistency-shard-orchestrator` per selected shard, up to four concurrently. Send its file list. Include the checks below for this skill’s children.
   - Reserve `<scratchpad>/consistency_{runid}_{shard-slug}.md` and give the orchestrator its absolute path for the report.

   - Save the manifest at `<scratchpad>/consistency_{runid}_manifest.txt`. Pass its path for the [read receipt check](scripts/check-read-receipt.py).

3. Collect each shard's digest in agent Report format with STATUS, BLOCKING count and lines, ADVISORY count and GOVERNS.

**Wave 2. Compare shard pairs.**

4. Use wave 1 GOVERNS fields to pair shards with overlapping activities or paths. Limit each run to 5 pairs.
5. Give `consistency-shard-orchestrator` the combined file lists for each pair. Merge the 3 child reports as in wave 1.
   - Reserve the report path as in step 2. The orchestrator removes duplicates of both shards' wave 1 findings.

**Merge and report.**

6. Merge resource findings with OK digests. Count broken links once per source-target pair. Include all unreachable paths. Verify completeness before printing `[BLOCKING] count=N`.
7. Rank ADVISORY findings by confidence and heuristic priority. Keep five across both waves.
8. Flag missing or refused workers, malformed digests, incomplete receipts and shard/pair blocking claims lacking verified citations.
   - Set STATUS `INCOMPLETE`. Keep failures pending. List affected shards or pairs with their MISSING lines. Withhold edits and "0 BLOCKING".

9. [Confirm findings](references/auto-review.md) this round for complete audits in both modes. Default to one report. Only `--auto` permits edit selection and repairs.

### `[KEY]` line and BLOCKING citations

Children add one `[KEY]` line under each finding. Only the shard-orchestrator deduplicates, following its agent file and [references/union-merge.md](references/union-merge.md).

Use this format for each finding. See §Report Format for the full template.

```
**<section>.<index>** - <human-readable header>
[KEY] section=<N> file=<path> lines=<n>,<n>,…
   - <body bullets>
```

**List every cited `file` line number under `lines`**, ascending and comma-separated. Never use ranges.

Cite conflicting rules at their source. In standards cite `[Instruction]` lines. Deduplication allows ±3 lines.

**CRITICAL: Cite the verification script and its result for every BLOCKING finding (#1, #6a).**

For #1 cite the [quote checker](scripts/verify-quote.py) exiting 0 for both quotes. For #6a cite [link checker](scripts/check-refs.py) or resource check output.

The [flowchart check](scripts/check-flowchart-links.py) verifies reciprocal links for readers. [Tests](scripts/tests/) cover audit tools.

## What this skill does NOT flag

Skip checks automated by `harness-perf-check` and `check-skill-authoring.py`, including marker counts, character budgets, density, CRITICAL ratio and frontmatter validation.

## Default state: no findings

In a medical-chatbot study, "non-essential gaps" accounted for about 77% of LLM judges’ false positives. Repeated false alarms can discourage audits.

**Start each heuristic with no findings.** Report only findings passing all three checks.

1. **Trade-offs.** Give one line each for the current wording’s benefit and cost.
2. **Actionable diff.** Propose a one-line change. Drop vague suggestions like *"consider X"*.
3. **HIGH or MEDIUM confidence.** Drop LOW findings silently.

### Confidence rubric

- **HIGH** means a precise defect with no plausible defense. Report **ISSUE**.
- **MEDIUM** means overlapping scenarios with debatable interpretation. Report **REVIEW**.
- **LOW** means a style preference without a specific defect. **Drop silently.**

See [research citations](references/research.md) for background. The [voting and merging comparison](assets/vote-vs-union-eval.md) and [supporting data](assets/vote-vs-union-eval-data.md) explain the merge choice.

## Heuristics (priority order)

Verify **BLOCKING** checks #1 and #6a by script. Only these checks can trigger automatic repairs. Report **ADVISORY** checks #2, #3, #4, #5, #6b, #7 and #8 for human review.

### 1. Contradictions - BLOCKING

Find direct conflicts no condition reconciles.
- "Always X" vs "never X" with shared scope.
- A skill says "do Y" while AGENTS.md says "do not Y" (or vice versa).
- Two skills give opposing guidance on the same situation.

Contradictions can produce inconsistent actions.

### 2. Unresolved trade-off tensions - ADVISORY

Look for valid rules that work alone but favor opposing actions in the same scenario. Neither specifies precedence.
- Opposing verbs ("DRY" vs "inline", "be concise" vs "explain in detail").
- Overlapping situations. Would both rules apply during the same refactor?
- Neither rule mentions the other in an `UNLESS` / `when X prefer Y` / `BUT when` clause.

Without explicit precedence, models favor the more prominent rule (ConInstruct, arXiv:2511.14342).

Do not flag "Centralize repeated artifacts (DRY) ... UNLESS extraction fails the readability + cognitive-load bars". The `UNLESS` clause specifies when to set DRY aside.

**Sub-check.** Accept `UNLESS X` only if a glossary entry, measurable criterion or concrete example makes X testable (CNL-P, arXiv:2508.06942). Flag ambiguous prose like "UNLESS it's reasonable".

### 3. Hidden instructions on AGENTS.md or *standards skills - ADVISORY

Check only the global AGENTS.md and `*-standards/SKILL.md` entry points.

Check for rules missing their own `[Instruction]` marker. Counts miss them.
- Sub-bullets that add rules, often unmarked or tagged `[Why]`.
- Bullets joining several clauses with AND.
- Lists buried inside Why/Example blocks.

Let the user choose. Suggest **generalize/merge** when sub-bullets work the same way and **split** otherwise.

**Exception for related steps.** Keep steps of one procedure under a single instruction when they impose no independent rules.

### 4. Merge or generalization opportunities - ADVISORY

Check whether one general rule could replace multiple rules or skills. Look for repeated guidance.
- Bullets differing only by a qualifier (tests or code).
- Skills whose `description` fields share roughly half or more of their triggers.
- Equivalent guidance at the same level of detail.
- One principle with two distinct `[Why]` clauses on different mechanisms.

Do NOT flag deliberate repetition at different levels of detail.

Merging duplicates cuts instructions. Models follow instructions less reliably beyond about 200 rules (Jaroslawicz 2025).

### 5. Misplaced CRITICAL marker - ADVISORY

Perf-check measures CRITICAL frequency. Check which rules carry it (Control Illusion, arXiv:2502.15851).

Look for **under-marked** rules. Other rules defer to them, yet they lack CRITICAL.

Leave missing `[Why]` checks under CRITICAL `[Instruction]` markers to harness-perf-check's `check.py`.

For HIGH confidence, cite the rules deferring to it.

### 6. Stale or unnecessary references - split

References across files ("see `<skill>`/`<section>`") can break after moves or renames. Some create unnecessary dependencies.

**6a. Broken links, unreachable resources and format dependencies, BLOCKING.** Main checks reachability from each `SKILL.md` through local links. Follow [skill-standards](../skill-standards/SKILL.md) when fixing an omission. Keep mandatory guidance inline.

Move workflow instructions into the skill or agent that uses them. Preserve literal fields and headings. Only shared parsers and validators that define accepted syntax belong in the resource check’s `CONTRACT_SCRIPTS`.

Children run `check-refs.py <file>...` on shard files. Report and cite each `<file>:<line> -> <target>` line as a BLOCKING finding.

**6b. Unnecessary coupling (ADVISORY, judgment).** Look for dependencies the skill could remove without changing its behavior.

When reading a shared format, flag indirect workflow dependencies the resource check missed. Cite the instruction and the workflow that should own it.

### 7. Term consistency / glossary - ADVISORY

Different names for the same concept can change how a model interprets instructions across files (CNL-P, arXiv:2508.06942).

Check each term.
- Instructions using different names for one action or object ("task" / "sub-step" / "work-item").
- Loose use of defined terms (e.g. `[Why]` marker vs casual "why" prose).
- One word with different meanings across files.

Flag synonyms only when distinguishing them changes required model actions. Cite every usage.

### 8. Harness opportunities - automation over AI - ADVISORY

Apply [task standards](../task-standards/SKILL.md) to instruction gaps. Identify deterministic checks for scripts, hooks or linters to perform instead of Claude.

- Steps where `grep`, `awk` or a script can count, compare or check presence or format.
- Rules that rely on the model's memory even though a `PreToolUse` or `Stop` hook could enforce them.
- A manual procedure repeated across two or more skills that one shared `scripts/` entry could replace.
- Prose restating a check an existing script already runs (e.g. `check-density.py`) instead of invoking it.

Exclude judgment calls such as which rule wins or which example to prune. Automation can require those decisions but cannot make them.

For HIGH confidence, name the mechanism and where to add it, such as a script path, hook event or settings key.

## Lifecycle

Only the **ensemble child** runs heuristics, solely on its assigned shard (§Two-wave flow).

1. Use the shard-orchestrator's file list plus AGENTS.md (read-only). Dispatch step 1 sets scope. Never resolve paths yourself.

2. Read every listed file and AGENTS.md fully. Grep can miss cross-file conflicts.
   - Load `skill-standards` to evaluate marker placement for heuristics #3 and #5.

3. Collect *draft* findings per heuristic using the rubric.
4. **Challenge each finding.** Defend the current wording in one written sentence.
   - If the defense explains how the rule actually works, **downgrade one tier** (HIGH→MEDIUM, MEDIUM→LOW, LOW→drop).

   - This counters the 88% over-flag rate when prompts encourage criticism (arXiv:2603.00539).

5. Apply §"Default state: no findings". Drop LOW findings. Require a file:line citation and one-line diff for MEDIUM and HIGH.
6. Write `(no findings)` for sections with no surviving findings. **Number findings as `<section>.<index>`**.
   - `<section>` is the §Heuristics number, `<index>` starts at `.1` within it (e.g. `2.1`, `2.2`). User references IDs to direct fixes (`apply 1.2, 3.1`).

## Report Format

Write a summary table and one section per heuristic, both in §Heuristics order.

**Example with findings**. Child reports require the `[KEY]` line (see §"`[KEY]` line and BLOCKING citations").

```
# Consistency Check - user (~/.claude)

[BLOCKING] count=1

## 1. Contradictions

**1.1** - `CLAUDE.md:67` vs `skills/foo/SKILL.md:12`
[KEY] section=1 file=CLAUDE.md lines=67
   - <conflict description>
   - <place A>: 1-3 lines
   - <place B>: 1-3 lines
   - <proposed change>: Not the entire diff per se, but the high level idea

## 2. Unresolved trade-off tensions

(no findings).

## ...
```

Remove `[KEY]` lines from all human-facing reports, including main’s final report. Only the shard-orchestrator needs them for deduplication.

Status: **OK** (no findings), **REVIEW** (user judgment needed), **ISSUE** (high-confidence problem), **INCOMPLETE** (a shard/pair failed to report - name it).

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for readers. Don't load it. The steps above take precedence. Regenerate the diagram whenever the flow changes.
