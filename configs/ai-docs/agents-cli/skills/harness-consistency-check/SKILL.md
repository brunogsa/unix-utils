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

Remove `--auto` before resolving scope. Default runs report findings. For complete auto rounds with findings, follow [auto review](references/auto-review.md) after merging.

## Modes (main vs shard-orchestrator vs ensemble child)

Shard the corpus to fit context. Sample each shard three times in parallel and keep the deduplicated union of their findings, since a single sample misses real defects.

| Role | Trigger | Behavior |
|---|---|---|
| **Main** | invoked from the top-level session (default) | wave 1: shards + dispatches shard-orchestrators (≤4 in flight); wave 2: pairs overlapping shards, re-dispatches at union scope; merges every digest into the final report |
| **Shard-orchestrator** | dispatched by main, once per shard per wave | spawns 3 `consistency-ensemble-child`, keeps the deduplicated union, returns a fixed-schema digest |
| **Ensemble child** | dispatched by `consistency-shard-orchestrator` | runs §Lifecycle on its own shard only, emits the raw `[KEY]`-tagged report |

[Instruction] **CRITICAL: An ensemble child performs its own sampling and may dispatch only a read-only custom-advisor consultation permitted by the global advisor policy.**

[Instruction] **CRITICAL: A no-argument invocation dispatches every shard the manifest emits - the default; never silently narrow the corpus, sample a subset, or stop early because the shard count looks expensive.**

A consistency audit's value is cross-file coverage; quietly narrowing the corpus reports 'no findings' for files it never read.

[Instruction] **A scoped invocation dispatches only the shard(s) whose slug matches the given skill name(s) or path(s), including more than one skill at once.**

`gen-shard-manifest.py` has no name filter, so scope at dispatch.

[Instruction] **Keep at most 4 shard-orchestrators in flight - dispatch a replacement the instant any digest lands, never waiting for the rest of the batch.**

A finished orchestrator frees its own slot plus its 3 children's, so refilling to 4 parents never exceeds the 16-agent `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` cap (4×3=16) - the hazard is deadlock, not slowness.

[Instruction] **Dispatch a shard-orchestrator's 3 ensemble children in one uncapped message.**

[Instruction] **Use pinned agents for shard sampling** - main dispatches [consistency-shard-orchestrator](../../agents/consistency-shard-orchestrator.md), which dispatches [consistency-ensemble-child](../../agents/consistency-ensemble-child.md).

[Instruction] **Forward each shard's own file list verbatim**, never the whole corpus - main to its shard-orchestrator, then unchanged again to its 3 children.

### Two-wave flow

**Wave 1 - shard and sample.**

1. Run `gen-shard-manifest.py [path]` - one `[SHARD] <slug>` block per skill dir plus a dedicated `claude-md` shard; dispatch follows the scoping rule above.

2. Dispatch `consistency-shard-orchestrator` per shard, per the ≤4 rolling window above, forwarding that shard's file list (the skill's own shard inlines heuristics for its children).
   - Mint `<scratchpad>/consistency_{runid}_{shard-slug}.md`; pass its absolute path for the orchestrator to write.

   - Save the manifest to `<scratchpad>/consistency_{runid}_manifest.txt`; pass its path for `scripts/check-read-receipt.py`.

3. Collect each shard's digest: STATUS, BLOCKING count + lines, ADVISORY count, GOVERNS (see the agent's own Report format).

**Wave 2 - cross-shard pairs.**

4. From the wave-1 GOVERNS fields, pair shards whose activities/paths overlap - capped at 5 pairs/run.
5. Re-dispatch `consistency-shard-orchestrator` per pair at the union of both shards' file lists, same 3-child union merge.
   - Mint its report path as in step 2; it dedups against both shards' wave-1 findings.

**Merge and report.**

6. Sum BLOCKING across OK digests and emit `[BLOCKING] count=N`. In report-only mode, rerun after the user applies blocking fixes. Cap runs at five rounds.

7. Take ADVISORY from every shard/pair, rank by confidence then heuristic priority, keep the top 5 for the whole run.
8. **Fail loud, never silent:** a shard/pair whose children all died, digest is malformed, read receipt stays INCOMPLETE, or BLOCKING findings all fail their citation gate -
   - makes the run's STATUS `INCOMPLETE`, naming the shard(s), never reported as "0 BLOCKING".

   - Show its MISSING lines in the final report; never count it clean.

### `[KEY]` line and BLOCKING citations

Children emit a `[KEY]` line under each finding - the shard-orchestrator runs the two-tier deduplication (see its own file and [references/union-merge.md](references/union-merge.md)); main never runs it directly.

Required emission (full per-finding template in §Report Format):

```
**<section>.<index>** - <human-readable header>
[KEY] section=<N> file=<path> lines=<n>,<n>,…
   - <body bullets>
```

[Instruction] **Emit `lines` as every line number the finding cites in `file`**, comma-separated and ascending - the defining line of each rule in the conflict, never a range. Cite the `[Instruction]` line, not its `[Why]`/`[Example]` child - the dedup tolerates ±3.

[Instruction] **CRITICAL: every BLOCKING finding (#1, #6a) carries a citation naming the script and result that verified it** - `verify-quote.py <file>` (exit 0, both quoted sides) for #1, or a `check-refs.py` output line for #6a.

## What this skill does NOT flag

Anything `performance-check` counts deterministically (marker counts, char budgets, density, CRITICAL ratio), or `skill-creator` already states (frontmatter/folder/description shape).

## Default state: no findings

LLM judges over-flag; ~77% of judge false positives are "non-essential gaps" (medical-chatbot study). Findings make users ignore the next run.

**Default state for every heuristic: no findings.** A finding ships ONLY when ALL three gates pass:

1. **Trade-offs**: pros and cons of keeping as-is (1-line each).
2. **Actionable diff**: specific 1-line change. Bare *"consider X"* drops.
3. **HIGH or MEDIUM confidence**; LOW drops silently.

### Confidence rubric

- **HIGH** - direct locatable defect, implausible to defend. Ships as **ISSUE**.
- **MEDIUM** - overlapping scenarios, arguable interpretation. Ships as **REVIEW**.
- **LOW** - stylistic preference, no specific defect. **Dropped silently.**

(Research citations: [references/research.md](references/research.md).)

## Heuristics (priority order)

**BLOCKING** (script-verified, fixes trigger a rerun): #1, #6a. **ADVISORY** (fixes never trigger a rerun): #2, #3, #4, #5, #6b, #7, #8.

### 1. Contradictions - BLOCKING

Two rules that disagree without a reconciling condition.

Look for:
- "Always X" vs "never X" with shared scope.
- A skill says "do Y" while AGENTS.md says "do not Y" (or vice versa).
- Two skills give opposing guidance on the same situation.

Contradictions cause **behavioral drift**.

### 2. Unresolved trade-off tensions - ADVISORY

Two rules that BOTH apply to overlapping scenarios but pull in opposite directions, with no explicit arbitration clause.

Distinguish from #1: both rules are individually valid; the gap is that neither names which one wins.

Look for:
- Opposing verbs ("DRY" vs "inline", "be concise" vs "explain in detail").
- Scenario overlap (would both fire during the same refactor?).
- No `UNLESS` / `when X prefer Y` / `BUT when` clause naming the other rule.

Models default to the higher-salience rule absent explicit arbitration (ConInstruct, arXiv:2511.14342).

Example of a *correctly* arbitrated pair (does NOT flag): "Centralize repeated artifacts (DRY) ... UNLESS extraction fails the readability + cognitive-load bars" - the `UNLESS` clause names exactly when DRY yields.

**Sub-check:** `UNLESS X` only counts as arbitration when X is testable - a glossary entry, measurable criterion, or concrete example (CNL-P, arXiv:2508.06942). Flag ambiguous prose like "UNLESS it's reasonable".

### 3. Hidden instructions on AGENTS.md or *standards skills - ADVISORY

Skip other files.

Bullet shapes that smuggle constraints past the `[Instruction]` count without their own marker.

Look for:
- Sub-bullets adding distinct constraints (often tagged `[Why]` or untagged).
- Multi-clause bullets joined by AND.
- Lists buried inside Why/Example blocks.

Fork (surface, user picks): **generalize/merge** when sub-bullets share a mechanism; **split** when they don't.

**Coherent-recipe carve-out** (do NOT flag): sub-`[Instruction]`s forming a coherent recipe under one parent mechanism may stay nested.

### 4. Merge or generalization opportunities - ADVISORY

Multiple rules / skills that could collapse into one stronger general rule.

Look for:
- Bullets differing only by a modifier (one for tests, one for code).
- Skill `description` fields overlapping ≳50% on triggers.
- Two copies saying the same thing at the same level of detail.
- One principle with two distinct `[Why]` clauses on different mechanisms.

Do NOT flag:
- Progressive disclosure - same idea at different detail levels, intentionally layered.

Merging duplicates buys back attention lost past ~200 instructions (Jaroslawicz 2025).

### 5. Misplaced CRITICAL marker - ADVISORY

Perf-check counts the CRITICAL ratio; this heuristic asks *whether the right rules carry it* (Control Illusion, arXiv:2502.15851).

Look for **under-marked** rules - a non-CRITICAL rule that other rules defer to.

Do NOT hand-check for a missing `[Why]` under a CRITICAL `[Instruction]` - harness-perf-check's `check.py` already settles that.

HIGH confidence cites the other rule(s) that defer to it.

### 6. Stale or unnecessary references - split

Cross-file references ("see `<skill>`/`<section>`") rot when targets rename or move, and can carry unnecessary coupling.

**6a. Broken refs - BLOCKING, scripted.** Run `check-refs.py <file>...` over the shard's files: every `<file>:<line> -> <target>` line is a BLOCKING finding, citation = that line.

**6b. Unnecessary coupling - ADVISORY, judgment.** Look for a coupling that could NOT exist and still keep that skill functioning.

### 7. Term consistency / glossary - ADVISORY

Same concept named differently across files breaks the prompt-as-API contract (CNL-P, arXiv:2508.06942).

Look for:
- Synonym proliferation in *imperative* contexts ("task" / "sub-step" / "work-item").
- Drift between a defined term and its loose use elsewhere (e.g. `[Why]` marker vs casual "why" prose).
- Term collisions (same word, different meaning across files).

Flag only when synonyms appear where the model must distinguish them to act and the difference matters for behavior - cite the different usages.

### 8. Harness opportunities - automation over AI - ADVISORY

A rule asking Claude to judge what a script, hook, or linter could settle by rule - AGENTS.md's `[Harness]` lens turned on the rule corpus itself.

Look for:
- Steps that count, diff, or check presence/format - a `grep`/`awk`/script settles those for free.
- A rule kept only by the model remembering it, where a `PreToolUse`/`Stop` hook would enforce it.
- One manual procedure repeated across ≥2 skills - one shared `scripts/` entry replaces N prose copies.
- Prose restating a check an existing script already runs (e.g. `check-density.py`) instead of invoking it.

Do NOT flag a judgment call (which rule wins, which example to prune) - automation gates those, never makes them.

HIGH confidence names the mechanism and plug-in point: script path, hook event, or settings key.

## Lifecycle

The **ensemble child** executes this, scoped to its shard - main and the shard-orchestrator never run heuristics themselves (see §Two-wave flow).

1. Use the shard's file list forwarded by the shard-orchestrator, plus AGENTS.md (read-only) - never resolve paths yourself; scoping happened at dispatch (step 1).

2. Read every file in the shard's list, plus AGENTS.md, in full - cross-file within the shard is the whole point, no grep shortcuts.
   - Load `skill-standards` too - heuristics #3, #5 judge marker placement against its rules.

3. For each heuristic, scan and collect *draft* findings against the rubric.
4. **Adversarial sanity-check.** For each draft, write one sentence defending the current state.
   - If the defense cites the rule's actual mechanism, **downgrade one tier** (HIGH→MEDIUM, MEDIUM→LOW, LOW→drop).

   - Counters the 88% over-flag rate under adversarial framing (arXiv:2603.00539).

5. Apply gates from §"Default state: no findings": drop LOW; survivors (MEDIUM/HIGH) need file:line + 1-line diff or drop.
6. Render. Sections with no surviving findings → `(no findings)`. **Number findings as `<section>.<index>`** -
   - `<section>` is the §Heuristics number, `<index>` starts at `.1` within it (e.g. `2.1`, `2.2`). User references IDs to direct fixes (`apply 1.2, 3.1`).

## Report Format

Summary table + per-heuristic sections, each in the same fixed order as the §Heuristics list.

**Example with findings** (the `[KEY]` line is mandatory in child reports - see §"`[KEY]` line and BLOCKING citations"):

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

`[KEY]` lines exist only for the shard-orchestrator's dedup - strip them before any report a human reads, including main's final merged report.

Status: **OK** (no findings), **REVIEW** (user judgment needed), **ISSUE** (high-confidence problem), **INCOMPLETE** (a shard/pair failed to report - name it).

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
