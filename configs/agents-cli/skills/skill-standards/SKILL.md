---
name: skill-standards
description: "Use when writing or editing a skill, including its description and supporting files. For evaluations use evaluate-skill. For AGENTS.md or CLAUDE.md use agents-md-standards."
user-invocable: false
words-budget: 2048
instructions-budget: 64
---

# Skill standards

- [Instruction] Load [personal-environment](../personal-environment/SKILL.md) before editing skill files.
  - [Why] Installed directories can be symlinks. Git tracks the versioned source.

- [Instruction] Load [instruct-why-pairs](../instruct-why-pairs/SKILL.md) before editing a `*-standards` skill, but not an ordinary skill.
  - [Why] Those skills carry `[Instruction]`/`[Why]`/`[Example]`/`CRITICAL` markers ordinary prose lacks.

- [Instruction] Use the [skill taxonomy](references/skill-taxonomy.md) to create or split skills, assign ownership, place formats or choose reference examples.
  - [Why] Independent callers need one owner for shared decisions.

[Budget overrides](references/budget-overrides.md) cover overages and exceptions. [Flowchart authoring](references/flowchart-authoring.md) covers workflow diagrams. [Agent dispatch](../dispatch-and-verify-agents/SKILL.md) covers delegation.

[Evaluate-skill](../evaluate-skill/SKILL.md) handles trigger tests, grading, comparisons and description optimization.

For frontmatter, see [cost and time caps](../../formats/frontmatter-caps.md) for exact fields and [Claude Code](https://code.claude.com/docs/en/skills) or [Codex](https://developers.openai.com/codex/skills/) for invocation settings.

## Before editing

- [Instruction] Use this skill directly when writing or editing SKILL.md. Never load `skill-creator` first.
  - [Why] The upstream guidance can conflict with this repo's rules for budgets and shared formats.

- [Instruction] Group links at the start of each `*-standards` skill, before its first section. Say when to follow each one. Keep literal examples of link syntax with their rules.
  - [Why] Readers can find the right guidance before starting work without opening every linked file.

## Skill structure

Each skill has a `SKILL.md` with YAML frontmatter and a Markdown body. Sessions load metadata, invocations load the body and specific cases load files in `references/`.

- [Instruction] Aim for fewer than 500 lines in SKILL.md. Trim repetition first. Only move material that meets the [optional reading rules](#optional-reading).
  - [Why] A shorter file saves no context if every caller still needs the same text elsewhere.

- [Instruction] Keep executable helpers in `scripts/` and output templates in `assets/`. Identify the step or tool that uses each one.
  - [Why] A tool can consume a template without loading its contents into the model's context.

## Frontmatter

| Field | Meaning in SKILL.md |
|---|---|
| `name` | Required identifier, up to 64 characters |
| `description` | Required trigger and purpose, up to 250 characters |
| `compatibility` | Optional environment requirements |
| `user-invocable` | Human command access, defaults to `true` |
| `disable-model-invocation` | Blocks automatic invocation when `true`, defaults to `false` |
| `instructions-budget` | Maximum marked instructions, required for `*-standards`, optional elsewhere |
| `words-budget` | Word limit, default 2048, maximum 4096 |
| `cap-*` | Optional dollar and minute limits with sample counts for time |

- [Instruction] Keep a skill's frontmatter, including its name and description, under ~100 words.
  - [Why] Frontmatter uses context even in sessions that never invoke the skill.

- [Instruction] Only the user may set or raise `instructions-budget` or `words-budget`.
  - [Why] Authors could otherwise make an overage disappear by changing the limit.

- [Instruction] Set a cost or time cap only when you can measure it reliably.
  - [Why] Frequent false alarms make real overruns easy to miss.

### Who can invoke the skill

The planned budget of 200 counts global AGENTS.md instructions, selected standards instructions, agents and skills the model can invoke in Claude Code. Omitted flags use the defaults above.

- [Instruction] Count each skill once unless `disable-model-invocation` is `true`.
  - [Why] Only model invocation affects this subtotal. `user-invocable` controls human access.

| Audience | `user-invocable` | `disable-model-invocation` | Skill contribution |
|---|---|---|---|
| Human and model | `true` | `false` | 1 |
| Model only | `false` | `false` | 1 |
| Human only | `true` | `true` | 0 |

- [Instruction] Set `user-invocable: false` for background guidance and internal operations that people never call directly.
  - [Why] Claude Code hides these commands from the slash menu and blocks direct invocation. The model can still use them.

- [Instruction] Set `disable-model-invocation: true` when only a human should start the skill.
  - [Why] Users can control when a workflow with side effects runs.

Codex uses `policy.allow_implicit_invocation: false` in `agents/openai.yaml` for manual invocation. Explicit `$skill` calls still work.

## Naming and discovery

- [Instruction] Name a callable skill for what the caller wants it to return or do.
  - [Why] Callers choose a skill by name before reading how it works.

  - [Example] `read-plan-tasks` returns the tasks in a plan. `measure-code-changes` measures a diff.

- [Instruction] Check a proposed name alongside the existing names nearest in meaning.
  - [Why] Two names can each read clearly alone and still send a caller to the wrong skill.

- [Instruction] State the skill's purpose and when to use it. Never list the topics it covers.
  - [Why] A client that reads only the first 250 characters can miss the trigger after a list.

- [Instruction] Give specific phrases and situations that should trigger the skill, even unexpected ones. When in doubt, favor triggering it.
  - [Why] Models tend to miss valid uses when the description gives only an abstract goal.

- [Instruction] Say what the skill writes by default in its description.
  - [Why] The caller decides whether to invoke the skill before loading its body.

  - [Example] The name `watch-pr` suggests observation. Its description tells callers that it pushes base updates and CI fixes by default.

## Public interfaces and ownership

- [Instruction] Tell callers what each operation accepts, returns and writes.
  - [Why] Callers can prepare inputs and use the result without reading the skill's private files.

- [Instruction] CRITICAL: Call another skill only through its public entry point.
  - [Why] The skill can then reorganize its files and steps without breaking callers.

  - [Example] A writer links to [doc-sections-standards](../doc-sections-standards/SKILL.md). That skill chooses which supporting files to load.

- [Instruction] Put code that independent callers use in a named shared package.
  - [Why] Changing one caller's private files should leave the others working.

- [Instruction] Keep public CLI commands shared across the agent tools in `agents-cli/scripts/`.
  - [Why] Independent callers need a stable command path outside any one skill.

- [Instruction] Check the user-maintained skills directory for private dependencies after editing.
  - [Why] The checker identifies the caller, line and owner, including for new skills.

  - [Example] `python3 ~/unix-utils/configs/agents-cli/scripts/check-skill-boundaries.py <skills-directory>`

- [Instruction] Inspect unresolved runtime paths and instructions manually.
  - [Why] Static checks can miss paths built at runtime.

The checker's `--show-data` option includes history and fixtures.

## Instructions and examples

- [Instruction] Explain why each directive matters.
  - [Why] Readers need the reason to handle cases the examples omit.

- [Instruction] Cite shared session rules instead of repeating them.
  - [Why] When a rule changes, readers may find two versions and be unable to tell which applies.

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

## Supporting files

- [Instruction] Make every supporting resource reachable from `SKILL.md`. Add a relative Markdown link where readers need it, including in another linked document. Explain when to follow it.
  - [Why] Readers can miss a rule or tool when the only way to find it is to browse the folder.

  - [Example] A workflow step links to a worked example. The example links to its diagrams.

- [Instruction] Link individual references, assets, script aliases and runnable tools. Group tests, internal helpers and history by directory. Exclude licenses, generated state and ignored files.
  - [Why] Readers need the exact tool for a task. A folder can guide maintainers to related implementation files.

### Optional reading

- [Instruction] CRITICAL: Keep prose in a separate file only when you can name a common case that skips it. State when to read it at the link.
  - [Why] A reference that everyone opens adds a file read without saving context.

- [Instruction] Inline required reading in SKILL.md or the step that always needs it. Trim it to fit or propose a budget override.
  - [Why] Readers can miss a required step when the instructions look optional.

- [Instruction] Keep SKILL.md tool-neutral. Put tool-specific steps in `references/claude-code.md` or `references/codex.md` and explain when to read each.
  - [Why] Each session needs instructions for just one tool.

- [Instruction] For a skill that supports several domains or frameworks, put each variant in its own `references/` file.
  - [Why] Separate files let callers read only the instructions for their framework or domain.

  - [Example] `cloud-deploy/SKILL.md` selects one of `references/aws.md`, `references/gcp.md` or `references/azure.md`.

```
cloud-deploy/
├── SKILL.md (workflow + selection)
└── references/
    ├── aws.md
    ├── gcp.md
    └── azure.md
```

### Splitting and naming

- [Instruction] Merge two bundled files if no run reads one without the other. Trim the result or justify a budget override.
  - [Why] Measuring each file separately hides the combined size that readers always load.

- [Instruction] Split a bundled file if no run ever needs both of its topics.
  - [Why] Every run otherwise loads a section it never uses.

  - [Example] A review reads either a local diff or a GitHub PR. Separate guides let each run skip the other mode's setup.

- [Instruction] When runs sometimes need both topics, split only if skipping one topic saves enough to justify another file read and a pointer.
  - [Why] A split adds a call and gives the reader a chance to miss a required step.

- [Instruction] Name bundled files and headings by content, never by position or number.
  - [Why] Numbers hide the subject and go stale when steps move.

  - [Example] Renaming `batch-end-2.md` to `batch-end-review.md` tells readers which file covers review even if the steps change order.

- [Instruction] Break bundled files past ~512 words into `## ` sections, except `assets/flowchart.md`.
  - [Why] Without headings, readers must scan the whole file to locate one topic.

- [Instruction] Give any `references/` file over ~300 lines its own table of contents.
  - [Why] Readers can locate a section without loading the entire file.

## Workflow skills

A workflow skill coordinates dependent steps.

- [Instruction] Give every workflow skill, and only workflow skills, an `assets/flowchart.md`.
  - [Why] Readers can trace decisions without loading the diagram on every invocation.

- [Instruction] Read the flowchart authoring guide before writing or regenerating a skill's diagram.
  - [Why] Its node IDs, section order and render checks keep both views of the workflow consistent.

## Shared behavior

- [Instruction] Use the same name for each flag, marker or step with the same behavior across skills.
  - [Why] Different names for one behavior force callers and searches to account for every variant.

- [Instruction] Give a skill an `--auto` mode unless it never asks the human anything and never makes a judgment call.
  - [Why] `--auto` lets a skill caller or an unattended run proceed without stalling on a human.

- [Instruction] In every skill, `--auto` accepts setup defaults, reports an error for setup questions without defaults and lets an AI judge decide the rest.
  - [Why] One meaning lets a caller pass `--auto` to any skill without learning a per-skill variant.

## Improving an unreliable skill

- [Instruction] Use `evaluate-skill` to reproduce a missed trigger or ignored instruction before rewriting the skill.
  - [Why] A faulty test can make a good description look ineffective. An early return in the trigger runner once did this.

- [Instruction] If agents rush a step, first describe what counts as complete so someone else can check every item.
  - [Why] A clear definition can prevent skipped work without slowing future runs.

  - [Example] Replace "produce a review" with "list each modified function and the test that covers it, or mark it untested."

- [Instruction] Add checks, subagents with fresh context or steps in separate contexts only if the revised rule still requires judgment and agents still skip work.
  - [Why] Every future run incurs the cost of those extra checks.
