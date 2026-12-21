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

Remove `--auto` before selecting files. By default, only report findings. In automatic mode, follow [auto review](references/auto-review.md) after merging each complete round with findings.

## Modes (main vs shard-orchestrator vs ensemble child)

Split files into groups (shards) that fit the context window. Run three independent reviews per shard in parallel. Keep every distinct finding because one review can miss defects.

| Role | Trigger | Behavior |
|---|---|---|
| **Main** | Default top-level call | Start up to 4 shard-orchestrators at once in wave 1. Review overlapping pairs in wave 2. Merge all summaries (digests) into the report. |
| **Shard-orchestrator** | Main starts one per shard per wave | Start 3 `consistency-ensemble-child` agents, remove duplicate findings and return a digest in the required format. |
| **Ensemble child** | `consistency-shard-orchestrator` starts it | Follow §Lifecycle only for the assigned shard. Return the raw report with `[KEY]` tags. |

[Instruction] **CRITICAL: Each ensemble child reviews the files itself. It may only request a read-only custom-advisor consultation allowed by the global advisor policy.**

[Instruction] **CRITICAL: With no arguments, dispatch every shard in the manifest. Never reduce coverage, select a sample or stop early because of cost.**

A narrower audit can claim files it skipped had no findings.

[Instruction] **If the user specifies a scope, dispatch only shards whose identifiers (slugs) match the supplied skill names or paths. Accept multiple skills at once.**

The [manifest generator](scripts/gen-shard-manifest.py) cannot filter by name. Select shards when dispatching.

[Instruction] **Run at most 4 shard-orchestrators at once. Dispatch a replacement as soon as each digest arrives.**

Four orchestrators and 12 children fill all 16 slots under `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`. Each completed orchestrator frees 4 slots. Exceeding the limit risks deadlock.

[Instruction] **Start each shard-orchestrator’s 3 ensemble children in one message without a cap.**

[Instruction] **Use each agent’s configured model.** Main starts [consistency-shard-orchestrator](../../agents/consistency-shard-orchestrator.md), which starts [consistency-ensemble-child](../../agents/consistency-ensemble-child.md).

[Instruction] **Pass each shard’s file list unchanged** from main to its shard-orchestrator and then to all 3 children. Never send the full collection.

### Two-wave flow

**Wave 1. Shard and sample.**

1. Run `gen-shard-manifest.py [path]` to list one `[SHARD] <slug>` block per skill directory and a separate `claude-md` shard. Apply the scope rules at dispatch.

   - Run the [resource check](scripts/check-resource-links.py) once per round for the selected skills. Use `python3 scripts/check-resource-links.py <skills-root> [skill-name ...]` from this skill’s directory.

   - Pass the manifest’s skills directory and all selected skill slugs, even in full audits. Exclude `claude-md`. Skip the check only for a `claude-md`-only audit.

   - Each resource run also checks all shared formats beside the resolved skills directory. Include format findings even when checking one skill.

   - On exit 1, cite each finding as blocking #6a. On exit 2 or missing output, mark the audit incomplete and withhold automatic edits.

2. Start one `consistency-shard-orchestrator` per selected shard, up to 4 at once. Pass its file list. For this skill’s shard, include the checks below for its children.
   - Reserve `<scratchpad>/consistency_{runid}_{shard-slug}.md` and give the orchestrator its absolute path for the report.

   - Save the manifest to `<scratchpad>/consistency_{runid}_manifest.txt` and pass its path for the [read receipt check](scripts/check-read-receipt.py).

3. Collect each shard's digest with STATUS, BLOCKING count and lines, ADVISORY count and GOVERNS. Follow the agent's Report format.

**Wave 2. Compare shard pairs.**

4. Use wave 1 GOVERNS fields to pair shards with overlapping activities or paths. Limit each run to 5 pairs.
5. Give `consistency-shard-orchestrator` the combined file lists for each pair. Merge the 3 child reports as in wave 1.
   - Reserve the report path as in step 2. The orchestrator removes duplicates of both shards' wave 1 findings.

**Merge and report.**

6. Merge resource findings with OK digests. Count each broken link once per source and target. Include every unreachable path. Print `[BLOCKING] count=N`.

   - In report-only mode, rerun after the user applies blocking fixes. Stop after five rounds.

7. Rank ADVISORY findings from all shards and pairs by confidence, then heuristic priority. Keep the top 5 across the run.
8. Check for shards or pairs where all children failed, the digest has the wrong format, the read receipt remains INCOMPLETE or every BLOCKING citation failed verification.
   - Set the run's STATUS to `INCOMPLETE` and name each affected shard or pair. Never report "0 BLOCKING" for a failed check.

   - Show its MISSING lines in the final report. Never count it as clean.

### `[KEY]` line and BLOCKING citations

Children add a `[KEY]` line under each finding. Only the shard-orchestrator removes duplicates, following its agent file and [references/union-merge.md](references/union-merge.md).

Use this format for each finding. See §Report Format for the full template.

```
**<section>.<index>** - <human-readable header>
[KEY] section=<N> file=<path> lines=<n>,<n>,…
   - <body bullets>
```

[Instruction] **List every cited line number in `file` under `lines`**, comma-separated in ascending order. Never use ranges.

Cite each conflicting rule’s `[Instruction]` line. Avoid `[Why]` and `[Example]` lines. Duplicate checks allow ±3 lines.

[Instruction] **CRITICAL: Cite the verification script and its result for every BLOCKING finding (#1, #6a).**

For #1 cite the [quote checker](scripts/verify-quote.py) with exit 0 for both quotes. For #6a cite the [link checker](scripts/check-refs.py) or resource check output.

The [flowchart check](scripts/check-flowchart-links.py) verifies reciprocal links for human readers. The [tests](scripts/tests/) cover the audit tools.

## What this skill does NOT flag

Skip checks that `performance-check` automates (marker counts, character budgets, density, CRITICAL ratio) and `skill-creator` rules for frontmatter, folders and descriptions.

## Default state: no findings

In a medical-chatbot study, "non-essential gaps" accounted for about 77% of LLM judges’ false positives. Too many false alarms can lead users to ignore audits.

**Start each heuristic with no findings.** Report a finding only if it passes all three checks.

1. **Trade-offs.** Give one line each for the benefit and cost of keeping the current wording.
2. **Actionable diff.** Propose a one-line change. Drop vague suggestions like *"consider X"*.
3. **HIGH or MEDIUM confidence.** Drop LOW findings silently.

### Confidence rubric

- **HIGH** means you can pinpoint the defect and see no plausible defense. Report it as **ISSUE**.
- **MEDIUM** means scenarios overlap and the interpretation is debatable. Report it as **REVIEW**.
- **LOW** means a style preference without a specific defect. **Drop it silently.**

See [research citations](references/research.md) for background. The [comparison of voting and merging](assets/vote-vs-union-eval.md) and [supporting data](assets/vote-vs-union-eval-data.md) explain the merge choice.

## Heuristics (priority order)

**BLOCKING** checks #1 and #6a require script verification. Their fixes trigger a rerun. Fixes for **ADVISORY** checks #2, #3, #4, #5, #6b, #7 and #8 never trigger one.

### 1. Contradictions - BLOCKING

Two rules contradict each other if no condition reconciles them.

Check for direct conflicts.
- "Always X" vs "never X" with shared scope.
- A skill says "do Y" while AGENTS.md says "do not Y" (or vice versa).
- Two skills give opposing guidance on the same situation.

Contradictory rules can lead to different actions in the same situation.

### 2. Unresolved trade-off tensions - ADVISORY

Two valid rules apply to the same scenario and favor opposing actions.

Each rule works alone. Neither says which wins when both apply.

Check where the rules overlap.
- Opposing verbs ("DRY" vs "inline", "be concise" vs "explain in detail").
- Overlapping situations. Would both rules apply during the same refactor?
- Neither rule mentions the other in an `UNLESS` / `when X prefer Y` / `BUT when` clause.

Without explicit precedence, models favor the more prominent rule (ConInstruct, arXiv:2511.14342).

Do not flag "Centralize repeated artifacts (DRY) ... UNLESS extraction fails the readability + cognitive-load bars". The `UNLESS` clause specifies when to set DRY aside.

**Sub-check.** Accept `UNLESS X` only if a glossary entry, measurable criterion or concrete example makes X testable (CNL-P, arXiv:2508.06942). Flag ambiguous prose like "UNLESS it's reasonable".

### 3. Hidden instructions on AGENTS.md or *standards skills - ADVISORY

Skip other files.

Check for rules missing their own `[Instruction]` marker. The count misses them.

Inspect these common hiding places.
- Sub-bullets that add rules, often unmarked or tagged `[Why]`.
- Bullets joining several clauses with AND.
- Lists buried inside Why/Example blocks.

Let the user choose. Suggest **generalize/merge** when sub-bullets work the same way and **split** otherwise.

**Exception for related steps.** Skip nested sub-`[Instruction]`s that describe one procedure under one parent mechanism.

### 4. Merge or generalization opportunities - ADVISORY

Check whether a single general rule could replace multiple rules or skills.

Check for repeated guidance.
- Bullets differing only by a qualifier (tests or code).
- Skills whose `description` fields share roughly half or more of their triggers.
- Two copies saying the same thing at the same level of detail.
- One principle with two distinct `[Why]` clauses on different mechanisms.

Do NOT flag deliberate repetition at different levels of detail.

Merging duplicates cuts instruction counts. Models follow instructions less reliably beyond about 200 rules (Jaroslawicz 2025).

### 5. Misplaced CRITICAL marker - ADVISORY

Perf-check measures how often CRITICAL appears. Check which rules carry it (Control Illusion, arXiv:2502.15851).

Look for **under-marked** rules. Other rules defer to them, yet they lack CRITICAL.

Leave missing `[Why]` checks under CRITICAL `[Instruction]` markers to harness-perf-check's `check.py`.

For HIGH confidence, cite the rules that defer to it.

### 6. Stale or unnecessary references - split

References across files ("see `<skill>`/`<section>`") can break after moves or renames. Some create unnecessary dependencies.

**6a. Broken links, unreachable resources and format dependencies, BLOCKING.** Main checks reachability from each `SKILL.md` through local links. Follow [skill-standards](../skill-standards/SKILL.md) when fixing an omission. Keep mandatory guidance inline.

Move workflow instructions into the skill or agent that uses them. Preserve literal fields and headings. Only shared parsers and validators that define accepted syntax belong in the resource check’s `CONTRACT_SCRIPTS`.

Children run `check-refs.py <file>...` over the shard's files. Report each `<file>:<line> -> <target>` line as a BLOCKING finding and cite that line.

**6b. Unnecessary coupling (ADVISORY, judgment).** Look for dependencies the skill could remove without changing its behavior.

When reading a shared format, flag indirect workflow dependencies the resource check missed. Cite the instruction and the workflow that should own it.

### 7. Term consistency / glossary - ADVISORY

Different names for the same concept can change how a model interprets instructions across files (CNL-P, arXiv:2508.06942).

Check how each term appears.
- Instructions using different names for one action or object ("task" / "sub-step" / "work-item").
- Loose use of defined terms (e.g. `[Why]` marker vs casual "why" prose).
- One word with different meanings across files.

Flag synonyms only when distinguishing them changes what the model must do. Cite each usage.

### 8. Harness opportunities - automation over AI - ADVISORY

Apply [task standards](../task-standards/SKILL.md) to gaps in the instructions. Identify checks a script, hook or linter can perform deterministically instead of Claude.

Look for work tools can do.
- Steps where `grep`, `awk` or a script can count, compare or check presence or format.
- Rules that rely on the model's memory even though a `PreToolUse` or `Stop` hook could enforce them.
- A manual procedure repeated across two or more skills that one shared `scripts/` entry could replace.
- Prose restating a check an existing script already runs (e.g. `check-density.py`) instead of invoking it.

Exclude judgment calls such as which rule wins or which example to prune. Automation can require those decisions but cannot make them.

For HIGH confidence, name the mechanism and where to add it, such as a script path, hook event or settings key.

## Lifecycle

Only the **ensemble child** runs the heuristics, and only on its assigned shard (see §Two-wave flow).

1. Use the shard-orchestrator's file list plus AGENTS.md (read-only). Step 1 of dispatch sets the scope. Never resolve paths yourself.

2. Read every listed file and AGENTS.md in full. A grep search can miss conflicts between files.
   - Load `skill-standards` to evaluate marker placement for heuristics #3 and #5.

3. For each heuristic, collect *draft* findings using the rubric.
4. **Challenge each finding.** Write one sentence defending the current wording.
   - If the defense explains how the rule actually works, **downgrade one tier** (HIGH→MEDIUM, MEDIUM→LOW, LOW→drop).

   - This counters the 88% over-flag rate when prompts encourage criticism (arXiv:2603.00539).

5. Apply §"Default state: no findings". Drop LOW findings. Keep MEDIUM and HIGH findings only with a file:line citation and a one-line diff.
6. Write `(no findings)` for sections with no surviving findings. **Number findings as `<section>.<index>`**.
   - `<section>` is the §Heuristics number, `<index>` starts at `.1` within it (e.g. `2.1`, `2.2`). User references IDs to direct fixes (`apply 1.2, 3.1`).

## Report Format

Write a summary table and one section per heuristic. Follow the §Heuristics order in both.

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

Remove `[KEY]` lines from every human-facing report, including main’s final report. Only the shard-orchestrator needs them to remove duplicates.

Status: **OK** (no findings), **REVIEW** (user judgment needed), **ISSUE** (high-confidence problem), **INCOMPLETE** (a shard/pair failed to report - name it).

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Don't load it. The steps above take precedence. Regenerate the diagram whenever the flow changes.
