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

Divide the files into shards that fit the context window. Run three parallel samples per shard and keep their deduplicated union. A single sample misses defects.

| Role | Trigger | Behavior |
|---|---|---|
| **Main** | Top-level invocation by default | Wave 1 dispatches up to 4 shard-orchestrators concurrently. Wave 2 reviews overlapping shards in pairs. Main merges all digests into the final report. |
| **Shard-orchestrator** | dispatched by main, once per shard per wave | spawns 3 `consistency-ensemble-child`, keeps the deduplicated union, returns a fixed-schema digest |
| **Ensemble child** | dispatched by `consistency-shard-orchestrator` | runs §Lifecycle on its own shard only, emits the raw `[KEY]`-tagged report |

[Instruction] **CRITICAL: An ensemble child performs its own sampling and may dispatch only a read-only custom-advisor consultation permitted by the global advisor policy.**

[Instruction] **CRITICAL: With no arguments, dispatch every shard in the manifest. Never narrow the corpus, sample a subset or stop early because of cost.**

A narrower audit can report 'no findings' for files it never read.

[Instruction] **For a scoped invocation, dispatch only shards whose slugs match the supplied skill names or paths. Accept multiple skills at once.**

`gen-shard-manifest.py` has no name filter, so scope at dispatch.

[Instruction] **Run at most 4 shard-orchestrators at once. Dispatch a replacement as soon as each digest arrives.**

Four orchestrators and their 12 children fill the 16-agent `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` limit. Each completed orchestrator frees 4 slots. Exceeding the limit risks deadlock.

[Instruction] **Dispatch a shard-orchestrator's 3 ensemble children in one uncapped message.**

[Instruction] **Use pinned agents for shard sampling.** Main dispatches [consistency-shard-orchestrator](../../agents/consistency-shard-orchestrator.md), which dispatches [consistency-ensemble-child](../../agents/consistency-ensemble-child.md).

[Instruction] **Forward each shard's own file list verbatim** from main to its shard-orchestrator and then to all 3 children. Never forward the entire corpus.

### Two-wave flow

**Wave 1. Shard and sample.**

1. Run `gen-shard-manifest.py [path]`. It produces one `[SHARD] <slug>` block per skill directory and a dedicated `claude-md` shard. Apply the scope rules above at dispatch.

2. Dispatch one `consistency-shard-orchestrator` per selected shard, up to 4 concurrently. Pass that shard's file list. This skill's own shard includes inline heuristics for its children.
   - Reserve `<scratchpad>/consistency_{runid}_{shard-slug}.md` and give the orchestrator its absolute path for the report.

   - Save the manifest to `<scratchpad>/consistency_{runid}_manifest.txt` and pass its path for `scripts/check-read-receipt.py`.

3. Collect each shard's digest with STATUS, BLOCKING count and lines, ADVISORY count and GOVERNS. Follow the agent's Report format.

**Wave 2. Compare shard pairs.**

4. Use wave 1 GOVERNS fields to pair shards with overlapping activities or paths. Limit each run to 5 pairs.
5. Dispatch `consistency-shard-orchestrator` for each pair using the union of both file lists. Merge the 3 child reports as in wave 1.
   - Reserve the report path as in step 2. The orchestrator removes duplicates of both shards' wave 1 findings.

**Merge and report.**

6. Sum BLOCKING across OK digests and emit `[BLOCKING] count=N`. In report-only mode, rerun after the user applies blocking fixes. Cap runs at five rounds.

7. Rank ADVISORY findings from all shards and pairs by confidence, then heuristic priority. Keep the top 5 across the run.
8. Check for shards or pairs where all children failed, the digest is malformed, the read receipt remains INCOMPLETE or every BLOCKING citation failed verification.
   - Set the run's STATUS to `INCOMPLETE` and name each affected shard or pair. Never report "0 BLOCKING" for a failed check.

   - Show its MISSING lines in the final report. Never count it as clean.

### `[KEY]` line and BLOCKING citations

Children emit a `[KEY]` line under each finding. Only the shard-orchestrator deduplicates findings, following its agent file and [references/union-merge.md](references/union-merge.md).

Use this format for each finding. See §Report Format for the full template.

```
**<section>.<index>** - <human-readable header>
[KEY] section=<N> file=<path> lines=<n>,<n>,…
   - <body bullets>
```

[Instruction] **List every cited line number in `file` under `lines`**, comma-separated in ascending order. Never use ranges.

Cite the defining `[Instruction]` line for each conflicting rule. Avoid `[Why]` and `[Example]` lines. Deduplication allows ±3 lines.

[Instruction] **CRITICAL: Cite the verification script and its result for every BLOCKING finding (#1, #6a).**

For #1 cite `verify-quote.py <file>` with exit 0 for both quotes. For #6a cite a `check-refs.py` output line.

## What this skill does NOT flag

Skip checks `performance-check` automates (marker counts, character budgets, density, CRITICAL ratio) and rules `skill-creator` already states about frontmatter, folders and descriptions.

## Default state: no findings

In a medical-chatbot study, "non-essential gaps" accounted for about 77% of LLM judges' false positives. Too many false positives can make users ignore the next audit.

**Start each heuristic with no findings.** Report a finding only if it passes all three checks.

1. **Trade-offs.** Give one line each for the benefit and cost of keeping the current wording.
2. **Actionable diff.** Give a specific one-line change. Drop a bare *"consider X"*.
3. **HIGH or MEDIUM confidence.** Drop LOW findings silently.

### Confidence rubric

- **HIGH** means a specific, locatable defect with no plausible defense. Report it as **ISSUE**.
- **MEDIUM** means scenarios overlap and the interpretation is debatable. Report it as **REVIEW**.
- **LOW** means a style preference without a specific defect. **Drop it silently.**

See [references/research.md](references/research.md) for the research citations.

## Heuristics (priority order)

**BLOCKING** checks #1 and #6a require script verification. Their fixes trigger a rerun. Fixes for **ADVISORY** checks #2, #3, #4, #5, #6b, #7 and #8 never trigger one.

### 1. Contradictions - BLOCKING

Two rules conflict when no condition reconciles them.

Look for:
- "Always X" vs "never X" with shared scope.
- A skill says "do Y" while AGENTS.md says "do not Y" (or vice versa).
- Two skills give opposing guidance on the same situation.

Contradictory rules can lead to different actions in the same situation.

### 2. Unresolved trade-off tensions - ADVISORY

Two valid rules apply to the same scenario and favor opposing actions.

Unlike #1, each rule works on its own. Neither states which takes precedence when both apply.

Look for:
- Opposing verbs ("DRY" vs "inline", "be concise" vs "explain in detail").
- Scenario overlap (would both fire during the same refactor?).
- No `UNLESS` / `when X prefer Y` / `BUT when` clause naming the other rule.

Without explicit precedence, models favor the more prominent rule (ConInstruct, arXiv:2511.14342).

Do not flag "Centralize repeated artifacts (DRY) ... UNLESS extraction fails the readability + cognitive-load bars". The `UNLESS` clause specifies when to set DRY aside.

**Sub-check.** Accept `UNLESS X` only if a glossary entry, measurable criterion or concrete example makes X testable (CNL-P, arXiv:2508.06942). Flag ambiguous prose like "UNLESS it's reasonable".

### 3. Hidden instructions on AGENTS.md or *standards skills - ADVISORY

Skip other files.

Look for constraints that lack their own `[Instruction]` marker and escape the count.

Look for:
- Sub-bullets adding distinct constraints (often tagged `[Why]` or untagged).
- Multi-clause bullets joined by AND.
- Lists buried inside Why/Example blocks.

Let the user choose. Suggest **generalize/merge** when sub-bullets share a mechanism and **split** when they differ.

**Exception for related steps.** Do not flag nested sub-`[Instruction]`s that describe one procedure under a single parent mechanism.

### 4. Merge or generalization opportunities - ADVISORY

Check whether a single general rule could replace multiple rules or skills.

Look for:
- Bullets differing only by a modifier (one for tests, one for code).
- Skill `description` fields overlapping ≳50% on triggers.
- Two copies saying the same thing at the same level of detail.
- One principle with two distinct `[Why]` clauses on different mechanisms.

Do NOT flag:
- Progressive disclosure repeats an idea at different levels of detail by design.

Merging duplicates reduces instruction counts. Adherence drops past about 200 instructions (Jaroslawicz 2025).

### 5. Misplaced CRITICAL marker - ADVISORY

Perf-check counts the CRITICAL ratio. This heuristic checks which rules carry it (Control Illusion, arXiv:2502.15851).

Look for **under-marked** rules. Other rules defer to them, yet they lack CRITICAL.

Leave missing `[Why]` checks under CRITICAL `[Instruction]` markers to harness-perf-check's `check.py`.

For HIGH confidence, cite the rules that defer to it.

### 6. Stale or unnecessary references - split

Cross-file references ("see `<skill>`/`<section>`") can break when targets move or change names. Some create unnecessary dependencies.

**6a. Broken refs, BLOCKING.** Run `check-refs.py <file>...` over the shard's files. Report each `<file>:<line> -> <target>` line as a BLOCKING finding and cite that line.

**6b. Unnecessary coupling (ADVISORY, judgment).** Look for dependencies the skill could remove without changing its behavior.

### 7. Term consistency / glossary - ADVISORY

Different names for the same concept can change how a model interprets instructions across files (CNL-P, arXiv:2508.06942).

Look for:
- Multiple names for the same action or object in *imperative* contexts ("task" / "sub-step" / "work-item").
- Drift between a defined term and its loose use elsewhere (e.g. `[Why]` marker vs casual "why" prose).
- Term collisions (same word, different meaning across files).

Flag synonyms only when distinguishing them changes what the model must do. Cite each usage.

### 8. Harness opportunities - automation over AI - ADVISORY

Apply [task standards](../task-standards/SKILL.md) to gaps in the instructions. Identify checks a script, hook or linter could perform deterministically in place of Claude.

Look for:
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

3. For each heuristic, scan and collect *draft* findings against the rubric.
4. **Adversarial sanity-check.** For each draft, write one sentence defending the current state.
   - If the defense cites the rule's actual mechanism, **downgrade one tier** (HIGH→MEDIUM, MEDIUM→LOW, LOW→drop).

   - Counters the 88% over-flag rate under adversarial framing (arXiv:2603.00539).

5. Apply §"Default state: no findings". Drop LOW findings. Keep MEDIUM and HIGH findings only with a file:line citation and a one-line diff.
6. Write `(no findings)` for sections with no surviving findings. **Number findings as `<section>.<index>`**.
   - `<section>` is the §Heuristics number, `<index>` starts at `.1` within it (e.g. `2.1`, `2.2`). User references IDs to direct fixes (`apply 1.2, 3.1`).

## Report Format

Write a summary table and one section per heuristic. Follow the §Heuristics order in both.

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

Remove `[KEY]` lines before showing any report to a human, including main's final merged report. Only the shard-orchestrator uses them for deduplication.

Status: **OK** (no findings), **REVIEW** (user judgment needed), **ISSUE** (high-confidence problem), **INCOMPLETE** (a shard/pair failed to report - name it).

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Don't load it. The steps above take precedence. Regenerate the diagram whenever the flow changes.
