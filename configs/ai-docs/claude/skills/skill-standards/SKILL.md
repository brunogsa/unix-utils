---
name: skill-standards
description: "Creating, editing, packaging, or evaluating a skill, or writing a SKILL.md description. Also load before editing CLAUDE.md or any *-standards skill (marker-authoring rules)."
user-invocable: false
words-budget: 2048
instructions-budget: 64
---

# Skill Standards

Rules for writing and maintaining Claude Code skills.

## Anatomy of a skill folder

```
skill-name/
├── SKILL.md (required)
│   ├── YAML frontmatter (name, description required)
│   └── Markdown instructions
└── Bundled resources (optional)
    ├── scripts/    - executable code for deterministic/repetitive tasks
    ├── references/ - docs loaded into context only as needed
    └── assets/     - files used in output (templates, icons, fonts)
```

## Optional cap keys

- [Instruction] Declare a cap in the optional keys `cap-usd`, `cap-developer-minutes` and `cap-harness-minutes` only where its measure is reliable.
  - [Why] A cap on a noisy measure flags runs that are fine, so audits learn to ignore it and a real overrun slips by.

- [Instruction] Write each cap key's value as a positive number with no unit sign.
  - [Why] `scripts/check-skill-caps.py` fails on a cap that breaks its key's format, so no audit compares against a malformed value.

  - [Example] `cap-usd` takes at most 2 decimals, and each minutes cap takes whole minutes.

  - [Example] Each minutes cap sits beside `cap-developer-minutes-runs` or `cap-harness-minutes-runs`, a positive integer: the run count the cap was picked from.

## Progressive disclosure

Each layer is paid on a different cadence - metadata every session, body every trigger, references only on demand - so each gets its own budget.

- [Instruction] Keep a skill's frontmatter - name plus description - under ~100 words.
  - [Why] Frontmatter loads whether or not the skill triggers, so every unrelated task pays for it.

- [Instruction] Keep the SKILL.md body under ~500 lines, splitting a layer into `references/` with a pointer saying when to read it once it grows past that.
  - [Why] Past ~500 lines each invocation pays for material most runs never reach.

- [Instruction] Give any `references/` file over ~300 lines its own table of contents.
  - [Why] A partial read then finds its section directly instead of pulling the whole file to locate one part.

- [Instruction] Split a skill spanning multiple domains or frameworks into one `references/` file per variant, rather than branching prose inside the body.
  - [Why] Branching prose makes every run load every variant, while a per-variant file loads only the one selected.

```
cloud-deploy/
├── SKILL.md (workflow + selection)
└── references/
    ├── aws.md
    ├── gcp.md
    └── azure.md
```

## Absorbed skill-creator tooling

`scripts/`, `agents/`, `references/schemas.md`, `eval-viewer/`, and `assets/` are absorbed locally from Anthropic's `skill-creator` plugin, not loaded at runtime.

- [Instruction] Never load `skill-creator` before authoring or editing a SKILL.md - this skill carries what matters.
  - [Why] The plugin cache is unversioned and can be overwritten, losing local fixes like `run_eval.py`'s early-return bug.

- [Instruction] Skim skill-creator's upstream changes for ideas worth stealing, never to re-sync wholesale.
  - [Why] Treating it as a live dependency again reintroduces the overwrite risk that absorbing it removed.

- [Instruction] Run this skill's eval loop (`scripts/run_loop.py`, `scripts/run_eval.py`, `eval-viewer/generate_review.py`) with `--model claude-sonnet-5` as the pass/fail bar.
  - [Why] Opus- and fable-class models trigger more reliably than sonnet, so grading against them tests the wrong population.

See [`references/eval-workflow.md`](references/eval-workflow.md) for the full run/grade/improve process.

## Before editing a skill

- [Instruction] Load `personal-environment` before editing any skill file.
  - [Why] `~/.claude/skills/` symlinks into `~/unix-utils/`; without its rules the commit fails from the wrong dir.

- [Instruction] Read [`references/marker-authoring.md`](references/marker-authoring.md) before editing a file that uses the marker convention - the global CLAUDE.md and every `*-standards` skill, but not an ordinary skill.
  - [Why] Those files carry `[Instruction]`/`[Why]`/`[Example]`/`CRITICAL` markers ordinary prose lacks.

## Descriptions

- [Instruction] State a skill's purpose and when to invoke it, never an inventory of what it covers.
  - [Why] Only the first 250 chars drive `/skills` routing (2.1.86+ cap) - an inventory burns budget, changing nothing.

- [Instruction] Name concrete trigger phrases and contexts explicitly, including non-obvious ones - bias toward over-triggering.
  - [Why] Models undertrigger by default - an abstract goal reads narrower than real scope, so explicit contexts close it.

## Output formats and examples

- [Instruction] Give a literal template to reproduce exactly when the skill's job is to produce a specific format.
  - [Why] A template removes every interpretation step between rule and artifact that prose describing the format cannot.

```markdown
## Report structure
ALWAYS use this exact template:
# [Title]
## Executive summary
## Key findings
## Recommendations
```

- [Instruction] Show input → output pairs for a behavior pattern such as commit message style, instead of describing it in prose.
  - [Why] A worked example teaches the mapping faster than an explanation of it.

## Bundled resources

### Earning the move out of SKILL.md

- [Instruction] CRITICAL: Move text into `references/` or `assets/` only when the move keeps those words out of context on typical runs.
  - [Why] An always-read reference loads the same words every run plus a Read round-trip, saving nothing.

  - [Example] Qualifying moves: conditional loads some invocations never read; files read only by a spawned subagent; late loads in marathon flows, read fresh after compactions.

- [Instruction] Keep a mandatory read - text opened at invocation time on every run - inside SKILL.md, trimmed under budget or covered by an honest `words-budget:` override.
  - [Why] Relocating it is a fake lazy-load that moves the words without saving any.

- [Instruction] Merge two bundled files back into one when no run reads either without the other, then trim or override honestly.
  - [Why] A co-loading pair is one file split in two, and each half then measures under a cap neither half respected.

### Splitting and naming

- [Instruction] Split a bundled file whose two topics never fire on the same run.
  - [Why] A mixed file makes every consumer load the branch it never takes - pure context tax on every run.

  - [Example] `wave5-emit.md` held mutually exclusive `## github mode` and `## local mode`; now `wave5-emit-github.md` + `wave5-emit-local.md`.

- [Instruction] Keep two co-firing topics in one file - split only when the skipped half outweighs the Read round-trip and pointer line it costs.
  - [Why] Fragmenting co-firing content trades a smaller file for an extra round-trip and a skippable step.

  - [Example] `review-principles.md`'s twelve principles run ~100 words each and are always read together - that one is a trim, not a split.

- [Instruction] Name every bundled file and every heading after what it contains, never after a position or number.
  - [Why] A positional name tells the reader nothing unopened, and rots when steps reorder.

  - [Example] Bad: `batch-end-2.md`, "steps 4-7 live elsewhere". Good: `batch-end-review.md`, "the repo-green gate, quality-gate tail, package, and finalize steps".

### Sizing and budget overrides

- [Instruction] Break any bundled file past ~512 words into `## ` sections; `assets/flowchart.md` is the sole exemption, being one indivisible diagram.
  - [Why] Without a landmark the reader scans the whole file to find one section, and a bigger budget can't fix that.

- [Instruction] Set an honest `words-budget:`/`lines-budget:` override on a bundled file whose size is fixed by an artifact it reproduces - a schema, a filled-in template, a realistic worked example.
  - [Why] Tightening can't shrink a faithful reproduction - a trim makes it wrong, a split scatters one thing apart.

- [Instruction] Propose that override to the user alongside the trim and split alternatives - never apply one on your own initiative.
  - [Why] The budget trade-off is the user's to own, per the same user-only rule `performance-check-principles-and-skills` sets.

- [Instruction] Raise an `assets/flowchart.md` budget without asking - the one exception, since the file is parked in assets and never loaded by the model.
  - [Why] Its words cost no context, so the gate measures a spend that never happens.

- [Instruction] Set every `words-budget:`/`lines-budget:` value to a power of 2 - 1024, 2048, 4096, 8192 - never a bespoke number like 5096.
  - [Why] A round doubling reads as a deliberate tier; a bespoke number reads as an unaudited guess.

- [Instruction] Trim toward the lower power first, and propose the doubling only once the file still exceeds it after that trim.
  - [Why] Doubling on a small overage buys 2x the budget for a few words, and the slack absorbs later additions unmeasured.

- [Instruction] Skip that trim-first step for `assets/flowchart.md` - raise straight to whichever power of 2 fits its current size.
  - [Why] It costs no context, so trimming it first strips diagram fidelity for a savings that doesn't exist.

- [Instruction] Move a worked example between files intact - never trim one to fit a budget.
  - [Why] An example earns its keep by being realistic, and realism is the first thing a size-driven trim takes away.

### Trimming a body over its budget

This specializes the two rules above for any skill: examples are what moves, so the intact-move rule gains a destination, and every example still moves whole.

- [Instruction] Move the lower-value examples of a SKILL.md body over its `words-budget` into that skill's `references/more-examples.md`.
  - [Why] Examples are the words a run most often does without, so moving them trims the body while keeping every rule.

- [Instruction] Keep inline every example an instruction depends on to be applied correctly.
  - [Why] Moving it leaves that instruction misapplied on every run that never opens the file.

- [Instruction] Carry one pointer in SKILL.md naming `references/more-examples.md` and the condition under which to open it.
  - [Why] That condition is the conditional read the earn-the-move rule requires, so a typical run never loads the file.

  - [Example] "Open `references/more-examples.md` only when a case falls outside the inline examples."

## Procedural skills

- [Instruction] Ship an `assets/flowchart.md` with every step-shaped skill: one mermaid flowchart of its own control flow.
  - [Why] Mermaid is a drift-prone second encoding of the steps that would tax every trigger in-body; assets keeps it free.

- [Instruction] Render that control flow twice in the same file - a `## Pseudo-code` section above the `## Flowchart` diagram - tagging each pseudo-code step with its diagram node id.
  - [Why] Each rendering is legible where the other is weakest, and shared ids turn drift into something `grep` finds.

- [Instruction] Read [`references/flowchart-authoring.md`](references/flowchart-authoring.md) before writing or regenerating a flowchart.
  - [Why] It carries the node-numbering scheme, collapse rule, classDef legend, and the `mmdc` validation step.

- [Instruction] Never restate a rule the global CLAUDE.md already owns - tasklist seeding for step-shaped skills, the dispatch-line render format.
  - [Why] A restated rule drifts from its source on the next edit, leaving two versions and no way to tell which one binds.

## Shared names and modes

- [Instruction] Give the same behavior the same name in every skill - flag, marker, step - per the global CLAUDE.md's "Search before creating" and "Centralize repeated artifacts".
  - [Why] One name per behavior keeps skills searchable and composable, while a second name for it splits every grep and caller.

- [Instruction] Give a skill an `--auto` mode unless it never asks the human anything and never makes a judgment call, since then it has nothing for `--auto` to answer.
  - [Why] `--auto` lets a skill caller or an unattended run proceed without stalling on a human.

- [Instruction] Give `--auto` the same meaning in every skill: take setup defaults, error on a setup question with none, and let an AI judge rule the rest.
  - [Why] One meaning lets a caller pass `--auto` to any skill without learning a per-skill variant.

## When a skill underperforms

- [Instruction] Rewrite a rushed step's completion criterion to be checkable by a third party and exhaustive over every item it covers, before adding any process.
  - [Why] Rewriting the criterion fixes rushing at zero runtime cost, cheaper than reaching for heavier process.

  - [Example] "produce a review" → "list every modified function, each with its covering test or explicitly marked untested."

- [Instruction] Add heavier machinery - gates, fresh-context subagents, steps behind a context boundary - only once the criterion is irreducibly fuzzy AND rushing persists after the rewrite.
  - [Why] Added process taxes every future run, so it has to be the second resort rather than the first.

- [Instruction] Test empirically via `scripts/run_eval.py` before rewriting the wording of a skill reported as not triggering or not followed.
  - [Why] A bug in the eval harness mimics a weak description - `run_eval.py`'s own early-return bug once caused this.
