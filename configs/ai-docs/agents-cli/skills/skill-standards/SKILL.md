---
name: skill-standards
description: "Creating, editing, packaging, or evaluating a skill, or writing a SKILL.md description, including a *-standards skill. For AGENTS.md or CLAUDE.md, use agents-md-standards instead."
user-invocable: false
words-budget: 2048
instructions-budget: 64
---

# Skill Standards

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
  - [Why] The cap checker rejects malformed values before an audit compares them.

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

- [Instruction] Keep a SKILL.md body tool-neutral, putting steps that differ by tool in `references/claude-code.md` or `references/codex.md` behind a pointer saying when to read each.
  - [Why] A session runs one tool, so the other tool's file never enters context.
  - [Example] A skill whose body states the shared rules, then points to `references/codex.md` for the CLI commands and to `references/claude-code.md` for the Task tool calls.

## Absorbed skill-creator tooling

`scripts/`, `agents/`, `references/schemas.md`, `eval-viewer/`, and `assets/` are absorbed locally from Anthropic's `skill-creator` plugin, not loaded at runtime.

- [Instruction] Never load `skill-creator` before authoring or editing a SKILL.md - this skill carries what matters.
  - [Why] The plugin cache is unversioned and can be overwritten, losing local fixes like `run_eval.py`'s early-return bug.

- [Instruction] Skim skill-creator's upstream changes for ideas worth stealing, never to re-sync wholesale.
  - [Why] Treating it as a live dependency again reintroduces the overwrite risk that absorbing it removed.

- [Instruction] Run this skill's eval loop (`scripts/run_loop.py`, `scripts/run_eval.py`) with `--model claude-sonnet-5` as the pass/fail bar.
  - [Why] Opus- and fable-class models trigger more reliably than sonnet, so grading against them tests the wrong population.

See [`references/eval-workflow.md`](references/eval-workflow.md) for the full run/grade/improve process.

See [`references/ab-eval.md`](references/ab-eval.md) before designing or running an A/B eval of a skill or agent variant.

## Before editing a skill

- [Instruction] Load `personal-environment` before editing any skill file.
  - [Why] `~/.claude/skills/` symlinks into `~/unix-utils/`; without its rules the commit fails from the wrong dir.

- [Instruction] Load [instruct-why-pairs](../instruct-why-pairs/SKILL.md) before editing a `*-standards` skill, but not an ordinary skill.
  - [Why] Those skills carry `[Instruction]`/`[Why]`/`[Example]`/`CRITICAL` markers ordinary prose lacks.

## Descriptions

- [Instruction] Name a callable skill for the result or effect its caller requests.
  - [Why] A caller chooses from names before it reads implementations.

  - [Example] `read-plan-tasks` returns tasks from a plan. `doc-sections-standards` supplies a reference convention.

- [Instruction] Check a proposed name alongside the existing names nearest in meaning.
  - [Why] Two names can each read clearly alone and still send a caller to the wrong skill.

  - [Example] `measure-code-changes` measures a diff. `record-learning` records what humans decided about review findings.

- [Instruction] State default writes in the skill description.
  - [Why] The caller decides whether to invoke the skill before loading its body.

  - [Example] A PR watcher that can push fixes names that effect in its description.

## Public entry points

To check the skill graph, supply the user-maintained skills directory to `python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/check-skill-boundaries.py <skills-directory>`. The check reads the current tree, including new skills. It reports the caller, line and provider for each static private dependency.

Use `--show-data` to inspect historical and fixture references separately. Review computed paths and natural-language instructions that cannot be resolved from literals.

- [Instruction] CRITICAL: Call another skill only through its public entry point.
  - [Why] A provider can reorganize its implementation when every caller depends only on its public contract.

  - [Example] Invoke `doc-sections-standards` by name or link to its root `SKILL.md`. The provider selects its own files and steps.

- [Instruction] Extract an independently needed job into a skill when existing public entry points cannot deliver it.
  - [Why] A caller that only needs validation would otherwise repeat a complete review or reach into its implementation.

- [Instruction] Keep a job with one skill owner and no independent invocation in that skill's private reference or `scripts/` directory.
  - [Why] A public entry point adds a routing decision and an interface no other caller needs.

  - [Example] Trace imports and operational calls, including agents, hooks and direct human or CLI invocations. Mentions in diagrams and examples do not count.

- [Instruction] Put code with independent consumers in a named shared package.
  - [Why] Shared code must survive changes to any one consumer's private implementation.

- [Instruction] Keep harness-wide public CLI entry points in `agents-cli/scripts/`.
  - [Why] Independent callers need a stable command path outside skill internals.

- [Instruction] Define the accepted inputs, returned result and write effects as the public contract for each operation.
  - [Why] A workflow can pass prepared inputs and use the result without reopening the provider's implementation.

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

- [Instruction] Break bundled files past ~512 words into `## ` sections, except `assets/flowchart.md`.
  - [Why] Without a landmark the reader scans the whole file to find one section, and a bigger budget can't fix that.

When a file exceeds its budget, apply [budget overrides and trimming](references/budget-overrides.md).

## Procedural skills

- [Instruction] Ship an `assets/flowchart.md` with every step-shaped skill.
  - [Why] Mermaid is a drift-prone second encoding of the steps that would tax every trigger in-body; assets keeps it free.

- [Instruction] Order procedural flowchart sections `## Glossary`, `## Flowchart`, then `## Pseudo-code`.
  - [Why] Readers need definitions before following decision branches or checking the same steps in pseudo-code.

- [Instruction] Read [`references/flowchart-authoring.md`](references/flowchart-authoring.md) before writing or regenerating a flowchart.
  - [Why] It defines node IDs, skill calls, and render checks so both views describe the same workflow.

- [Instruction] Cite shared session rules instead of repeating them.
  - [Why] A restated rule drifts from its source on the next edit, leaving two versions and no way to tell which one binds.
  - [Example] Pass a scoped task to [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md) to obtain its dispatch result.

## Shared names and modes

- [Instruction] Give the same behavior the same name in every skill - flag, marker, step.
  - [Why] One name per behavior keeps skills searchable and composable, while a second name for it splits every grep and caller.

- [Instruction] Give a skill an `--auto` mode unless it never asks the human anything and never makes a judgment call.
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
