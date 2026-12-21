---
name: skill-standards
description: "Creating, editing, packaging, or evaluating a skill, or writing a SKILL.md description, including a *-standards skill. For AGENTS.md or CLAUDE.md, use agents-md-standards instead."
user-invocable: false
words-budget: 2048
instructions-budget: 64
---

# Skill Standards

- [Instruction] Load [instruct-why-pairs](../instruct-why-pairs/SKILL.md) before editing a `*-standards` skill, but not an ordinary skill.
  - [Why] Those skills carry `[Instruction]`/`[Why]`/`[Example]`/`CRITICAL` markers ordinary prose lacks.

For testing, grading and improvement, follow the [eval workflow](references/eval-workflow.md).

Before comparing skill or agent variants, read [A/B evaluations](references/ab-eval.md).

For maintenance, see the [helper modules](scripts/), [type checker settings](scripts/pyrightconfig.json) and [tests](scripts/tests/).

For overages, follow [budget overrides and trimming](references/budget-overrides.md).

Before distribution, [validate](scripts/quick_validate.py) the skill and [package it](scripts/package_skill.py). The eval workflow links grading and reporting tools.

- [Instruction] Read [flowchart authoring](references/flowchart-authoring.md) before writing or regenerating a flowchart.
  - [Why] It defines node IDs, skill calls, and render checks so both views describe the same workflow.

For agent dispatch, see [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).

Open [authoring examples](references/more-examples.md) when you need a model for naming, client differences, file placement or delegation.

## Who owns a rule or format

- [Instruction] Put reusable policy and priorities in `*-standards` as instruction/why pairs.
  - [Why] Reviewers need the reason to apply a rule when cases differ.

- [Instruction] Give independent writers and readers one public owner for each shared format.
  - [Why] Writers and readers can otherwise disagree about valid fields or variants.

  - [Example] A reviewer reads finding fields. A caller that only forwards the file path needs no format guide.

- [Instruction] Create a `*-format` skill only when no existing public guide or tool defines the shared format independently.
  - [Why] Duplicating an authoritative schema creates two places to update.

- [Instruction] Describe the structure, grammar, fields, variants and examples in plain prose in format skills.
  - [Why] Readers need to recognize a valid artifact without following a workflow.

- [Instruction] Default format skills to `user-invocable: false`.
  - [Why] Workflows load them when handling the artifact.

- [Instruction] Keep decisions, step order and side effects in the workflow that performs them.
  - [Why] Reading a format should never trigger a write or publication.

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

- [Instruction] Set each optional limit (`cap-usd`, `cap-developer-minutes` and `cap-harness-minutes`) only if you can measure that cost or time reliably.
  - [Why] Too many false alarms lead auditors to ignore real overruns.

- [Instruction] Write each cap key's value as a positive number with no unit sign.
  - [Why] The cap checker rejects malformed values before an audit compares them.

  - [Example] `cap-usd` takes at most 2 decimals, and each minutes cap takes whole minutes.

  - [Example] Beside each time limit, `cap-developer-minutes-runs` or `cap-harness-minutes-runs` records how many runs you used to set it. The count is a positive integer.

## Progressive disclosure

Sessions load metadata, invocations load instructions and specific cases load references. Each has a budget.

- [Instruction] Keep a skill's frontmatter, including its name and description, under ~100 words.
  - [Why] Frontmatter uses context even in sessions that never invoke the skill.

- [Instruction] Keep the SKILL.md body under ~500 lines. If it grows longer, move a section into `references/` and explain when to read it.
  - [Why] Beyond ~500 lines, each invocation loads material most runs never use.

- [Instruction] Give any `references/` file over ~300 lines its own table of contents.
  - [Why] Readers can locate a section without loading the entire file.

- [Instruction] For a skill that supports several domains or frameworks, put each variant in its own `references/` file.
  - [Why] Separate files let callers read only the instructions for their framework or domain.

```
cloud-deploy/
├── SKILL.md (workflow + selection)
└── references/
    ├── aws.md
    ├── gcp.md
    └── azure.md
```

- [Instruction] Keep SKILL.md tool-neutral. Put tool-specific steps in `references/claude-code.md` or `references/codex.md` and explain when to read each.
  - [Why] Each session needs instructions for just one tool.

## Absorbed skill-creator tooling

This skill includes local copies of Anthropic's `skill-creator` resources in `scripts/`, `agents/`, `references/schemas.md`, `eval-viewer/`, and `assets/`. It never loads the plugin at runtime.

- [Instruction] Never load `skill-creator` before authoring or editing a SKILL.md. This skill includes the relevant guidance.
  - [Why] An update can overwrite the unversioned cache and undo fixes like the one for `run_eval.py`'s early return.

- [Instruction] Review changes to Anthropic's `skill-creator` for ideas. Never replace the entire local copy.
  - [Why] Replacing the whole plugin would erase local fixes.

- [Instruction] Use `scripts/run_loop.py` and `scripts/run_eval.py` with `--model claude-sonnet-5` to decide whether a skill passes.
  - [Why] Opus and Fable trigger skills more reliably than Sonnet, so they can hide failures Sonnet users would see.

## Before editing a skill

- [Instruction] Group links at the start of each `*-standards` skill, before its first section. Say when to follow each one. Keep literal examples of link syntax with their rules.
  - [Why] Readers can find the right guidance before starting work without opening every linked file.

- [Instruction] Load `personal-environment` before editing any skill file.
  - [Why] `~/.claude/skills/` links to `~/unix-utils/`. Committing from the wrong directory fails.

- [Instruction] Explain why each directive matters.
  - [Why] Readers need the reason to handle cases the examples omit.

## Descriptions

- [Instruction] Name a callable skill for what the caller wants it to return or do.
  - [Why] Callers choose a skill by name before reading how it works.

- [Instruction] Check a proposed name alongside the existing names nearest in meaning.
  - [Why] Two names can each read clearly alone and still send a caller to the wrong skill.

- [Instruction] Say what the skill writes by default in its description.
  - [Why] The caller decides whether to invoke the skill before loading its body.

## Public entry points

Run `python3 ~/unix-utils/configs/agents-cli/scripts/check-skill-boundaries.py <skills-directory>` on the user-maintained skills directory.

The check reports private dependencies by caller, line and owner, including new skills.

Use `--show-data` for history and fixtures. Manually check unresolved runtime paths and instructions.

- [Instruction] CRITICAL: Call another skill only through its public entry point.
  - [Why] The skill can then reorganize its files and steps without breaking callers.

- [Instruction] Create a skill for an independent task that lacks a public entry point.
  - [Why] Callers needing only validation can skip the full review.

- [Instruction] Keep single-workflow tasks and formats private, including tools in `scripts/` and templates in `assets/`.
  - [Why] Private files can change with their workflow.

  - [Example] Trace imports and actual calls from agents, hooks, people or the CLI. Mentions in diagrams and examples do not count.

- [Instruction] Put code that independent callers use in a named shared package.
  - [Why] Changing one caller's private files should leave the others working.

- [Instruction] Keep public CLI commands shared across the agent tools in `agents-cli/scripts/`.
  - [Why] Independent callers need a stable command path outside any one skill.

- [Instruction] Tell callers what each operation accepts, returns and writes.
  - [Why] Callers can prepare inputs and use the result without reading the skill's private files.

- [Instruction] State the skill's purpose and when to use it. Never list the topics it covers.
  - [Why] Since 2.1.86, `/skills` uses only the first 250 characters to choose a skill. A list can push the trigger out.

- [Instruction] Give specific phrases and situations that should trigger the skill, even unexpected ones. When in doubt, favor triggering it.
  - [Why] Models tend to miss valid uses when the description gives only an abstract goal.

## Output formats and examples

- [Instruction] Provide an exact template when a skill requires a specific output format.
  - [Why] A caller can copy a template without guessing where each field belongs.

```markdown
## Report structure
ALWAYS use this exact template:
# [Title]
## Executive summary
## Key findings
## Recommendations
```

- [Instruction] Show paired inputs and outputs for behavior patterns such as commit message style.
  - [Why] A pair shows readers at a glance how the input becomes the output.

## Bundled resources

- [Instruction] Make every supporting resource reachable from `SKILL.md`. Add a relative Markdown link where readers need it, including in another linked document. Explain when to follow it.
  - [Why] Readers can miss a rule or tool when the only way to find it is to browse the folder.

- [Instruction] Link individual references, assets, script aliases and runnable tools. Group tests, internal helpers and history by directory. Exclude licenses, generated state and ignored files.
  - [Why] Readers need the exact tool for a task. A folder can guide maintainers to related implementation files.

### Earning the move out of SKILL.md

- [Instruction] CRITICAL: Move text into `references/` or `assets/` only if typical runs can then skip reading it.
  - [Why] Reading a reference every time loads the same words and adds a Read call.

- [Instruction] Keep text that every run reads at startup in SKILL.md. Trim it to fit the budget or justify a `words-budget:` override.
  - [Why] Moving required reading to another file leaves the model with just as much to read.

- [Instruction] Merge two bundled files if no run reads one without the other. Trim the result or justify a budget override.
  - [Why] Measuring each file separately hides the combined size that readers always load.

### Splitting and naming

- [Instruction] Split a bundled file if no run ever needs both of its topics.
  - [Why] Every run otherwise loads a section it never uses.

- [Instruction] Keep topics used together in one file. Split only if skipping one topic saves enough to justify another Read call and a pointer.
  - [Why] A split adds a call and gives the reader a chance to miss a required step.

- [Instruction] Name bundled files and headings by content, never by position or number.
  - [Why] Numbers hide the subject and go stale when steps move.

### Sizing and budget overrides

- [Instruction] Break bundled files past ~512 words into `## ` sections, except `assets/flowchart.md`.
  - [Why] Without headings, readers must scan the whole file to locate one topic.

## Procedural skills

- [Instruction] Include `assets/flowchart.md` in every skill with a sequence of steps.
  - [Why] Mermaid can fall out of sync with the steps. Keeping the diagram in assets saves context on each trigger.

- [Instruction] Order procedural flowchart sections `## Glossary`, `## Flowchart`, then `## Pseudo-code`.
  - [Why] Readers need definitions before following decision branches or checking the same steps in pseudo-code.

- [Instruction] Cite shared session rules instead of repeating them.
  - [Why] When a rule changes, readers may find two versions and be unable to tell which applies.

## Shared names and modes

- [Instruction] Use the same name for each flag, marker or step with the same behavior across skills.
  - [Why] Different names for one behavior force callers and searches to account for every variant.

- [Instruction] Give a skill an `--auto` mode unless it never asks the human anything and never makes a judgment call.
  - [Why] `--auto` lets a skill caller or an unattended run proceed without stalling on a human.

- [Instruction] In every skill, `--auto` accepts setup defaults, reports an error for setup questions without defaults and lets an AI judge decide the rest.
  - [Why] One meaning lets a caller pass `--auto` to any skill without learning a per-skill variant.

## When a skill underperforms

- [Instruction] If agents rush a step, first describe what counts as complete so someone else can check every item.
  - [Why] A clear definition can prevent skipped work without slowing future runs.

- [Instruction] Add checks, subagents with fresh context or steps in separate contexts only if the revised rule still requires judgment and agents still skip work.
  - [Why] Every future run incurs the cost of those extra checks.

- [Instruction] When someone reports a missed trigger or ignored instruction, test the report with `scripts/run_eval.py` before rewriting the skill.
  - [Why] An eval bug can make a good description look ineffective. An early return in `run_eval.py` once did this.
