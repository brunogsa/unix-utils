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

See [`references/eval-workflow.md`](references/eval-workflow.md) for how to test a skill, grade the results and improve it.

See [`references/ab-eval.md`](references/ab-eval.md) before designing or running an A/B eval of a skill or agent variant.

For maintenance, see the [helper modules](scripts/), [type checker settings](scripts/pyrightconfig.json) and [tests](scripts/tests/).

When a file exceeds its budget, apply [budget overrides and trimming](references/budget-overrides.md).

Before distribution, [validate](scripts/quick_validate.py) the skill and [package it](scripts/package_skill.py). The [eval workflow](references/eval-workflow.md) links to grading and reporting tools.

- [Instruction] Read [`references/flowchart-authoring.md`](references/flowchart-authoring.md) before writing or regenerating a flowchart.
  - [Why] It defines node IDs, skill calls, and render checks so both views describe the same workflow.

For agent dispatch, see [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).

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

Every session loads the metadata. Each time the skill runs, it loads the instructions and reads references as needed. Each part has its own budget.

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
  - [Example] A skill states the shared rules, then points to `references/codex.md` for CLI commands and `references/claude-code.md` for Task tool calls.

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

  - [Example] `read-plan-tasks` returns tasks from a plan. `doc-sections-standards` supplies a reference convention.

- [Instruction] Check a proposed name alongside the existing names nearest in meaning.
  - [Why] Two names can each read clearly alone and still send a caller to the wrong skill.

  - [Example] `measure-code-changes` measures a diff. `record-learning` records what humans decided about review findings.

- [Instruction] Say what the skill writes by default in its description.
  - [Why] The caller decides whether to invoke the skill before loading its body.

  - [Example] A PR watcher that can push fixes names that effect in its description.

## Public entry points

Run `python3 ~/unix-utils/configs/agents-cli/scripts/check-skill-boundaries.py <skills-directory>` on the user-maintained skills directory.

The check scans the current tree, including new skills. When a file refers directly to another skill's private files, it reports the caller, line and skill that owns them.

Use `--show-data` to inspect historical and fixture references separately. Check paths built at runtime and written instructions by hand when the script cannot identify the target.

- [Instruction] CRITICAL: Call another skill only through its public entry point.
  - [Why] The skill can then reorganize its files and steps without breaking callers.

  - [Example] Invoke `doc-sections-standards` by name or link to its root `SKILL.md`. That skill chooses its own files and steps.

- [Instruction] If callers need a task on its own and no existing public entry point provides it, make it a separate skill.
  - [Why] A caller needing only validation would otherwise have to repeat a full review or use its private files.

- [Instruction] If only one skill owns a task and nobody runs it separately, keep it in that skill's private reference or `scripts/` directory.
  - [Why] A separate skill gives callers another choice to consider that none of them needs.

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
  - [Example] Link to a worked example from the relevant step. Link the diagrams from that example. Mark background reading and human-only material as optional.

- [Instruction] Link individual references, assets, script aliases and runnable tools. Group tests, internal helpers and history by directory. Exclude licenses, generated state and ignored files.
  - [Why] Readers need the exact tool for a task. A folder can guide maintainers to related implementation files.

### Earning the move out of SKILL.md

- [Instruction] CRITICAL: Move text into `references/` or `assets/` only if typical runs can then skip reading it.
  - [Why] Reading a reference every time loads the same words and adds a Read call.

  - [Example] Some runs skip a reference. Only a subagent reads its own instructions. Long workflows load later steps after compaction.

- [Instruction] Keep text that every run reads at startup in SKILL.md. Trim it to fit the budget or justify a `words-budget:` override.
  - [Why] Moving required reading to another file leaves the model with just as much to read.

- [Instruction] Merge two bundled files if no run reads one without the other. Trim the result or justify a budget override.
  - [Why] Measuring each file separately hides the combined size that readers always load.

### Splitting and naming

- [Instruction] Split a bundled file if no run ever needs both of its topics.
  - [Why] Every run otherwise loads a section it never uses.

  - [Example] In `wave5-emit.md`, each run needed either `## github mode` or `## local mode`. Splitting it into `wave5-emit-github.md` and `wave5-emit-local.md` lets each run skip one.

- [Instruction] Keep topics used together in one file. Split only if skipping one topic saves enough to justify another Read call and a pointer.
  - [Why] A split adds a call and gives the reader a chance to miss a required step.

  - [Example] Readers always use all twelve principles in `review-principles.md`, at ~100 words each. Trimming keeps them together.

- [Instruction] Name every bundled file and every heading after what it contains, never after a position or number.
  - [Why] A number gives no clue to the contents and goes stale when steps change order.

  - [Example] Bad: `batch-end-2.md`, "steps 4-7 live elsewhere". Good: `batch-end-review.md`, "the repo-green gate, quality-gate tail, package, and finalize steps".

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
  - [Example] Give `dispatch-and-verify-agents` a clearly defined task and use the result it returns.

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

  - [Example] Replace "produce a review" with "list every modified function and its test, or mark the function untested."

- [Instruction] Add checks, subagents with fresh context or steps in separate contexts only if the revised rule still requires judgment and agents still skip work.
  - [Why] Every future run incurs the cost of those extra checks.

- [Instruction] When someone reports a missed trigger or ignored instruction, test the report with `scripts/run_eval.py` before rewriting the skill.
  - [Why] An eval bug can make a good description look ineffective. An early return in `run_eval.py` once did this.
