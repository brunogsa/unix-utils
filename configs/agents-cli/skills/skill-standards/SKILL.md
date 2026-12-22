---
name: skill-standards
description: "Use when writing or editing a skill, including its description and supporting files. For evaluations use evaluate-skill. For AGENTS.md or CLAUDE.md use agents-md-standards."
user-invocable: false
words-budget: 2048
instructions-budget: 64
---

# Skill standards

AI!: It seems the headings here should be revisited.

AI!: Not sure this the bullet below is needed. This repo AGENTS.md should provide enough info about the symlinks of it and so. The personal-environment skill should load when needed and provide the adittional details/knowledge

AI!: Not sure this should instruction below is necessary. I think that either instruct-why-pairs should be a format, not a skill, and the instruction is kept. Or, the skill is kept and it loads by itself when needed and it appears here just as a link/reference, not as a instruction. Also, there is a why important below that is, the instruct-why-pairs serve for controlling in a more deterministic way the instruction budget, for an advance context management

[Instruction and reason pairs](../instruct-why-pairs/SKILL.md) give standards a consistent structure so the audit can count instructions against their budgets.

AI!: The why below seems slop. I think the point is more about having a proper organization for this repo, and a more consistent shape for them, making it easier for me keep up with the harness evolution

- [Instruction] Use the [skill taxonomy](references/skill-taxonomy.md) to create or split skills, assign ownership, place formats or choose reference examples.
  - [Why] Consistent names, roles and file locations make it easier to follow the harness as it changes.

[Budget overrides](references/budget-overrides.md) cover overages and exceptions. [Flowchart authoring](references/flowchart-authoring.md) covers workflow diagrams. [Agent dispatch](../dispatch-and-verify-agents/SKILL.md) covers delegation.

AI!: The line below and the evaluate-skill descriptions should mention "eval" at a point, to make sure people understand this is about evals.

[Evaluate-skill](../evaluate-skill/SKILL.md) runs evals to test triggers, grade outputs, compare variants and improve descriptions.

For frontmatter, see [cost and time caps](../../formats/frontmatter-caps.md) for exact fields and [Claude Code](https://code.claude.com/docs/en/skills) or [Codex](https://developers.openai.com/codex/skills/) for invocation settings.

## Rules and links in standards

- [Instruction] Within skills, use instruction and reason pairs only in `*-standards/SKILL.md`. Every such file needs at least one pair.
  - [Why] The audit counts rules in the entry point. A rule in a reference would escape that count.

AI!: Remove the bullet below. I no longer use skill-creator a loooong time.

- [Instruction] Group links at the start of each `*-standards` skill, before its first section. Say when to follow each one. Keep literal examples of link syntax with their rules.
  - [Why] Readers can find the right guidance before starting work without opening every linked file.

## Skill files and size limits

Each skill has a `SKILL.md` with YAML frontmatter and a Markdown body. Sessions load metadata, invocations load the body and specific cases load files in `references/`.

AI!: I guess we should make the bullet below CRITICAL. I have been seeing lots of references that are not really lazy loadable, and was gamed by AI to keep the lines limit

- [Instruction] CRITICAL: Aim for fewer than 500 lines in `SKILL.md`. Cut repetition first. Move only [optional reading](#optional-reading) out of the file.
  - [Why] A shorter file saves no context if every caller still needs the same text elsewhere.

AI!: Not sure if the bullet below should be 2 instructions

- [Instruction] Keep executable helpers in `scripts/` and output templates in `assets/`.
  - [Why] A tool can use a template without loading it into the model's context.

- [Instruction] Identify the step or tool that uses each helper or template.
  - [Why] A reader needs to know when to run the helper or use the template.

## Frontmatter fields

- [Instruction] Run `python3 configs/agents-cli/scripts/check-skill-authoring.py` from the repo root after editing skills.
  - [Why] The check finds invalid fields and misplaced rules across all personal skills.

AI!: instructions-budget dont even make sense out of *standards files. I think we should have a "linter" that blocks / instruct-why-pairs out of *standards files, and only in its SKILL.md file (never in its references etc), and one that requires them to contain those.

AI!: We should have linters that verify ALL Skills frontmatter are valid, considering those below, including its char limits, accept values etc


| Field | Meaning in SKILL.md |
|---|---|
| `name` | Required identifier, up to 64 characters |
| `description` | Required trigger and purpose, up to 250 characters |
| `compatibility` | Optional text describing environment requirements |
| `user-invocable` | Human command access, defaults to `true` |
| `disable-model-invocation` | Blocks automatic invocation when `true`, defaults to `false` |
| `instructions-budget` | Maximum marked instructions, required and valid only in `*-standards/SKILL.md` |
| `words-budget` | Word limit, default 2048, maximum 4096 |
| `cap-*` | Optional dollar and minute limits with sample counts for time |


AI!: Just to ensure I dont forget, skill's descriptions should tell what you find there, what you get, when to use etc

AI!: The bullet below should include the cap-* frontmatters

- [Instruction] Only the user may set or raise `instructions-budget`, `words-budget` or `cap-*` fields.
  - [Why] An author could hide an overage by changing the limit.

- [Instruction] Set a cost or time cap only when you can measure it reliably.
  - [Why] Frequent false alarms make real overruns easy to miss.

### Who can invoke the skill

AI!: The perf-budget should be handled by harness-perf-check skill, not here. Here, we should at most explain that a disable-model-invocation=true does not always load in context, so remember to set it if only the user is intended to invoke it

Omitted flags use the defaults above.

| Audience | `user-invocable` | `disable-model-invocation` |
|---|---|---|
| Human and model | `true` | `false` |
| Model only | `false` | `false` |
| Human only | `true` | `true` |

- [Instruction] Set `user-invocable: false` for background guidance and internal operations that people never call directly.
  - [Why] Claude Code hides these commands from the slash menu and blocks direct invocation. The model can still use them.

- [Instruction] Set `disable-model-invocation: true` when only a human should start the skill.
  - [Why] Claude Code leaves its description out of the model's context until the user invokes it.

Codex uses `policy.allow_implicit_invocation: false` in `agents/openai.yaml` for manual invocation. Explicit `$skill` calls still work.

## Names and triggers

- [Instruction] Name a callable skill for what the caller wants it to return or do.
  - [Why] Callers choose a skill by name before reading how it works.

  - [Example] `read-plan-tasks` returns the tasks in a plan. `measure-code-changes` measures a diff.

AI!: I guess the main point about the one below, and it should be CRITICAL, is that the "trigger" for skills should ideally not overlapp, so LLM does not get confused when to invoque each one.

- [Instruction] CRITICAL: Compare the name and triggers with similar skills. Give each request one clear match.
  - [Why] Overlapping triggers can send a model to the wrong skill.

- [Instruction] Describe when to use the skill, what it does and what the caller gets. Skip topic lists.
  - [Why] A client that reads only the first 250 characters can miss the trigger after a list.

- [Instruction] Give specific phrases and situations that should trigger the skill, even unexpected ones.
  - [Why] Models tend to miss valid uses when the description gives only an abstract goal.

- [Instruction] Say what the skill writes by default in its description.
  - [Why] The caller decides whether to invoke the skill before loading its body.

## Public entry points and shared tools

- [Instruction] Tell callers what each operation accepts, returns and writes.
  - [Why] Callers can prepare inputs and use the result without reading the skill's private files.

AI!: About the one below, ensure that if a skill need to mention an internal of another skill, that is a sign it needs to be a new skill. Ensure that is clear somewhere here. The second point is that, thus, we never call another skill references/internals directly, nor an entrypoint of a skill anchor.

- [Instruction] CRITICAL: Call another skill only through its `SKILL.md`, never a heading, reference or internal file.
  - [Why] The skill can then reorganize its files and steps without breaking callers.

  - [Example] A writer links to [doc-sections-standards](../doc-sections-standards/SKILL.md). That skill chooses which supporting files to load.

- [Instruction] When another caller needs a private step, consider extracting it into its own skill.
  - [Why] A step with independent callers may need its own public entry point.

AI!: This is kind of slop. Unslop it, brofy, and explain better about the agents-cli/scripts and agents-cli/formats for shared globals. Remove duplication if any.

- [Instruction] Put reusable code in a named package and shared commands in `agents-cli/scripts/`.
  - [Why] Callers need stable imports and commands when another skill moves its files.

- [Instruction] Put formats with independent readers or writers in `agents-cli/formats/`.
  - [Why] Writers and readers can agree on the same fields without opening each other's files.

- [Instruction] Check the user-maintained skills directory for private dependencies after editing.
  - [Why] The checker identifies the caller, line and owner, including for new skills.

  - [Example] `python3 ~/unix-utils/configs/agents-cli/scripts/check-skill-boundaries.py <skills-directory>`

## Rules and output templates

- [Instruction] Explain why each directive matters.
  - [Why] Readers need the reason to handle cases the examples omit.

- [Instruction] Cite shared session rules instead of repeating them.
  - [Why] When a rule changes, readers may find two versions and be unable to tell which applies.

AI!: Below you should mention the agents/formats folder, and probably specify which folder (assets?) the templates generally lives at. Also, the template should have the structure. A separated prose should explain how to use that template.

- [Instruction] For fixed output, put the exact template in `assets/` for one skill or with its shared format in `agents-cli/formats/`.
  - [Why] A caller can copy the structure without guessing where each field belongs.

- [Instruction] Explain how to fill in the template outside the template itself.
  - [Why] Readers can copy it without carrying instructions into their output.

## Links to supporting files

- [Instruction] Make every supporting resource reachable from `SKILL.md`. Add a relative Markdown link where readers need it, including in another linked document. Explain when to follow it.
  - [Why] Readers can miss a rule or tool when the only way to find it is to browse the folder.

  - [Example] A workflow step links to a worked example. The example links to its diagrams.

- [Instruction] Link individual references, assets, script aliases and runnable tools. Group tests, internal helpers and history by directory. Exclude licenses, generated state and ignored files.
  - [Why] Readers need the exact tool for a task. A folder can guide maintainers to related implementation files.

### Optional reading

AI!: I think below we arent talking only about prose. Any reference-like file should behave like that, right?

- [Instruction] CRITICAL: Separate material the model reads only if a common case skips it. State when to read it at the link.
  - [Why] A reference that everyone opens adds a file read without saving context.

AI!: The why below is also incomplete. Without inlining an "always-on" piece, it maskarades the budgets, allowing AI to game them.

- [Instruction] Inline required reading in SKILL.md or the step that always needs it. Trim it to fit or propose a budget override.
  - [Why] Splitting required reading hides its total cost from file budgets and makes required steps look optional.

- [Instruction] Keep SKILL.md tool-neutral. Put tool-specific steps in `references/claude-code.md` or `references/codex.md` and explain when to read each.
  - [Why] Each session needs instructions for just one tool.

- [Instruction] For a skill that supports several domains or frameworks, put each variant in its own `references/` file.
  - [Why] Separate files let callers read only the instructions for their framework or domain.

  - [Example] `cloud-deploy/SKILL.md` selects one of `references/aws.md`, `references/gcp.md` or `references/azure.md`.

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

## Workflow diagrams

AI!: Just be sure, do we still have "workflow" skills, or are they "action skills" now?

A workflow is an action skill that coordinates dependent steps. A single operation can be an action without a workflow.

- [Instruction] Include `assets/flowchart.md` for every action that coordinates a workflow and only for those actions.
  - [Why] Readers can trace decisions without loading the diagram on every invocation.

AI!: The flowchart-authoring guide should a link below

- [Instruction] Read the flowchart authoring guide before writing or regenerating a skill's diagram.
  - [Why] Its node IDs, section order and render checks keep both views of the workflow consistent.

## Flags and automatic mode

- [Instruction] Use the same name for each flag, marker or step with the same behavior across skills.
  - [Why] Different names for one behavior force callers and searches to account for every variant.

AI!: I think the below server for action skills only, right?

- [Instruction] Give a skill an `--auto` mode unless it never asks the human anything and never makes a judgment call.
  - [Why] `--auto` lets a skill caller or an unattended run proceed without stalling on a human.

- [Instruction] In every skill, `--auto` accepts setup defaults, reports an error for setup questions without defaults and lets an AI judge decide the rest.
  - [Why] One meaning lets a caller pass `--auto` to any skill without learning a per-skill variant.

## Missed triggers and skipped steps

- [Instruction] Use `evaluate-skill` to reproduce a missed trigger or ignored instruction before rewriting the skill.
  - [Why] A faulty test can make a good description look ineffective. An early return in the trigger runner once did this.

- [Instruction] If agents rush a step, first describe what counts as complete so someone else can check every item.
  - [Why] A clear definition can prevent skipped work without slowing future runs.

  - [Example] Replace "produce a review" with "list each modified function and the test that covers it, or mark it untested."

- [Instruction] Add checks, subagents with fresh context or steps in separate contexts only if the revised rule still requires judgment and agents still skip work.
  - [Why] Every future run incurs the cost of those extra checks.
