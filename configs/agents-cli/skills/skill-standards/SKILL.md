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
  - [Why] Noisy caps flag acceptable runs, so auditors ignore them and miss real overruns.

- [Instruction] Write each cap key's value as a positive number with no unit sign.
  - [Why] The cap checker rejects malformed values before an audit compares them.

  - [Example] `cap-usd` takes at most 2 decimals, and each minutes cap takes whole minutes.

  - [Example] Each minutes cap sits beside `cap-developer-minutes-runs` or `cap-harness-minutes-runs`. The positive integer records how many runs informed the cap.

## Progressive disclosure

Metadata loads every session, the body loads on each trigger, and references load on demand. Each has its own budget.

- [Instruction] Keep a skill's frontmatter, including its name and description, under ~100 words.
  - [Why] Frontmatter uses context even in sessions that never invoke the skill.

- [Instruction] Keep the SKILL.md body under ~500 lines. If it grows longer, move a section into `references/` and explain when to read it.
  - [Why] Beyond ~500 lines, each invocation loads material most runs never use.

- [Instruction] Give any `references/` file over ~300 lines its own table of contents.
  - [Why] Readers can locate a section without loading the entire file.

- [Instruction] For a skill that supports several domains or frameworks, put each variant in its own `references/` file.
  - [Why] Branches in the skill body make every run load every variant. Separate files let callers load only one.

```
cloud-deploy/
├── SKILL.md (workflow + selection)
└── references/
    ├── aws.md
    ├── gcp.md
    └── azure.md
```

- [Instruction] Keep SKILL.md tool-neutral. Put tool-specific steps in `references/claude-code.md` or `references/codex.md` and explain when to read each.
  - [Why] A session runs one tool, so the other tool's file never enters context.
  - [Example] A skill whose body states the shared rules, then points to `references/codex.md` for the CLI commands and to `references/claude-code.md` for the Task tool calls.

## Absorbed skill-creator tooling

This skill includes local copies of Anthropic's `skill-creator` resources in `scripts/`, `agents/`, `references/schemas.md`, `eval-viewer/`, and `assets/`. It never loads the plugin at runtime.

- [Instruction] Never load `skill-creator` before authoring or editing a SKILL.md. This skill includes the relevant guidance.
  - [Why] An update can overwrite the unversioned cache and undo fixes like the one for `run_eval.py`'s early return.

- [Instruction] Review upstream changes to `skill-creator` for ideas. Never replace the local copy wholesale.
  - [Why] A full sync can overwrite the local fixes that copying the plugin here protected.

- [Instruction] Run this skill's eval loop (`scripts/run_loop.py`, `scripts/run_eval.py`) with `--model claude-sonnet-5` as the pass/fail bar.
  - [Why] Opus- and fable-class models trigger more reliably than sonnet, so grading against them tests the wrong population.

See [`references/eval-workflow.md`](references/eval-workflow.md) for the full run/grade/improve process.

See [`references/ab-eval.md`](references/ab-eval.md) before designing or running an A/B eval of a skill or agent variant.

## Before editing a skill

- [Instruction] Load `personal-environment` before editing any skill file.
  - [Why] `~/.claude/skills/` links to `~/unix-utils/`. Committing from the wrong directory fails.

- [Instruction] Load [instruct-why-pairs](../instruct-why-pairs/SKILL.md) before editing a `*-standards` skill, but not an ordinary skill.
  - [Why] Those skills carry `[Instruction]`/`[Why]`/`[Example]`/`CRITICAL` markers ordinary prose lacks.

- [Instruction] Explain the decision behind each directive in a skill.
  - [Why] Readers need the reason to handle cases the examples omit.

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

Run `python3 ~/unix-utils/configs/agents-cli/scripts/check-skill-boundaries.py <skills-directory>` on the user-maintained skills directory.

The check scans the current tree, including new skills. It reports the caller, line and provider for each static private dependency.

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
  - [Why] Since 2.1.86, `/skills` uses only the first 250 characters for routing. A list can displace the trigger.

- [Instruction] Name concrete trigger phrases and contexts, including non-obvious ones. Favor over-triggering.
  - [Why] Models tend to miss valid uses when the description gives only an abstract goal.

## Output formats and examples

- [Instruction] Give a literal template to reproduce exactly when the skill's job is to produce a specific format.
  - [Why] A literal template lets the caller reproduce the format without guessing how to interpret a description.

```markdown
## Report structure
ALWAYS use this exact template:
# [Title]
## Executive summary
## Key findings
## Recommendations
```

- [Instruction] Show paired inputs and outputs for behavior patterns such as commit message style.
  - [Why] A worked example teaches the mapping faster than an explanation of it.

## Bundled resources

### Earning the move out of SKILL.md

- [Instruction] CRITICAL: Move text into `references/` or `assets/` only when the move keeps those words out of context on typical runs.
  - [Why] Reading a reference every time loads the same words and adds a Read call.

  - [Example] Some runs skip a conditional reference. Only a spawned subagent reads its instructions. Long workflows load later steps after compaction.

- [Instruction] Keep text that every run reads at invocation in SKILL.md. Trim it to fit the budget or declare a justified `words-budget:` override.
  - [Why] Moving a mandatory read to another file saves no context.

- [Instruction] Merge two bundled files if no run reads one without the other. Trim the result or justify a budget override.
  - [Why] Measuring each file separately hides the combined size that readers always load.

### Splitting and naming

- [Instruction] Split a bundled file if no run ever needs both of its topics.
  - [Why] Every run otherwise loads a section it never uses.

  - [Example] `wave5-emit.md` covered mutually exclusive `## github mode` and `## local mode` sections. Each has its own file in `wave5-emit-github.md` and `wave5-emit-local.md`.

- [Instruction] Keep topics used together in one file. Split only if skipping one topic saves enough to justify another Read call and a pointer.
  - [Why] A split adds a call and gives the reader a chance to miss a required step.

  - [Example] Readers always use all twelve principles in `review-principles.md`, at ~100 words each. Trimming keeps them together.

- [Instruction] Name every bundled file and every heading after what it contains, never after a position or number.
  - [Why] A number gives no clue to the contents and goes stale when steps change order.

  - [Example] Bad: `batch-end-2.md`, "steps 4-7 live elsewhere". Good: `batch-end-review.md`, "the repo-green gate, quality-gate tail, package, and finalize steps".

### Sizing and budget overrides

- [Instruction] Break bundled files past ~512 words into `## ` sections, except `assets/flowchart.md`.
  - [Why] Without headings, readers must scan the whole file to locate one topic.

When a file exceeds its budget, apply [budget overrides and trimming](references/budget-overrides.md).

## Procedural skills

- [Instruction] Ship an `assets/flowchart.md` with every step-shaped skill.
  - [Why] Mermaid can fall out of sync with the steps. Keeping the diagram in assets saves context on each trigger.

- [Instruction] Order procedural flowchart sections `## Glossary`, `## Flowchart`, then `## Pseudo-code`.
  - [Why] Readers need definitions before following decision branches or checking the same steps in pseudo-code.

- [Instruction] Read [`references/flowchart-authoring.md`](references/flowchart-authoring.md) before writing or regenerating a flowchart.
  - [Why] It defines node IDs, skill calls, and render checks so both views describe the same workflow.

- [Instruction] Cite shared session rules instead of repeating them.
  - [Why] A restated rule drifts from its source on the next edit, leaving two versions and no way to tell which one binds.
  - [Example] Pass a scoped task to [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md) to obtain its dispatch result.

## Shared names and modes

- [Instruction] Use the same name for each flag, marker or step with the same behavior across skills.
  - [Why] Different names for one behavior force callers and searches to account for every variant.

- [Instruction] Give a skill an `--auto` mode unless it never asks the human anything and never makes a judgment call.
  - [Why] `--auto` lets a skill caller or an unattended run proceed without stalling on a human.

- [Instruction] In every skill, `--auto` accepts setup defaults, reports an error for setup questions without defaults and lets an AI judge decide the rest.
  - [Why] One meaning lets a caller pass `--auto` to any skill without learning a per-skill variant.

## When a skill underperforms

- [Instruction] Before adding process to a rushed step, rewrite its completion criterion so a third party can check every item it covers.
  - [Why] A precise criterion can prevent skipped work without adding runtime.

  - [Example] "produce a review" → "list every modified function, each with its covering test or explicitly marked untested."

- [Instruction] Add gates, fresh-context subagents or steps in separate contexts only if the rewritten criterion remains inherently subjective AND the rushing continues.
  - [Why] Every future run incurs the cost of those extra checks.

- [Instruction] When someone reports a missed trigger or ignored instruction, test the report with `scripts/run_eval.py` before rewriting the skill.
  - [Why] An eval bug can make a good description look ineffective. An early return in `run_eval.py` once did this.
