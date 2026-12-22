---
name: agents-md-standards
description: "Load before creating or editing any AGENTS.md or CLAUDE.md, in any repo, including the global one and how agents discover them. For a report-only review, use agents-md-review."
instructions-budget: 16
---

# Repository instruction files

Use these rules when writing repository instructions. [agents-md-review](../agents-md-review/SKILL.md) uses the same rules to review them.

- [Instruction] Load [instruct-why-pairs](../instruct-why-pairs/SKILL.md) before editing the global AGENTS.md.
  - [Why] The global instruction count misses rules without markers.

AI!: bro, wtf. Initially it feels this below can be removed.

- [Instruction] Consult [client loading](references/client-loading.md) when adding or moving an instruction file, supporting another client, or investigating a loading problem.
  - [Why] Clients resolve instruction files differently.

AI!: The bullet below does not help me understand what is this about and why is this important

- [Instruction] Consult [examples and evidence](references/examples-and-evidence.md) when deciding what belongs in an unfamiliar repository type or justifying a guideline.
  - [Why] The examples record the evidence behind the repository-specific choices.

## Instruction format

AI!: I think saying "in plain prose" can be misleading, or at least inacurate. The point here is that we should FORBID instruct-why-pairs in repos AGENTS.md, since that is a personal mechanism for controlling performance budgets.

- [Instruction] Write every repo's AGENTS.md or CLAUDE.md in plain prose without `[Instruction]`/`[Why]` markers, unix-utils and its companion repos included.
  - [Why] Repo files have no marker budget, so markers add noise and can conflict with the team's format.

## What belongs in the file

AI!: This file needs to be unslopped and brofied.

- [Instruction] Put repository-wide guidance at the root. Limit rules for a package, platform or subsystem to the places they apply.
  - [Why] Unrelated guidance takes up context and can lead an agent to apply the wrong rule.

AI!: I think saying "agent cannot discover" can limit it wrongly. Even when agents can discover that, an index is sometimes helpful, even if via a link/reference.

- [Instruction] Document exact commands for important workflows an agent cannot discover from the repository.
  - [Why] A plausible substitute can exercise a different build or miss the project's checks.
  - [Example] Give the repository test command, the directory to run it from and any required services when the default command would test the wrong environment.

- [Instruction] Keep non-obvious constraints that affect implementation or verification.
  - [Why] If only maintainers know a constraint, agents may assume a default that breaks the workflow.
  - [Example] Supported platforms, the source of generated files, or a boundary a test must exercise.

- [Instruction] Link to the canonical source of shared guidance using the repository's link conventions.
  - [Why] If two copies disagree, the agent has to guess which rule applies.

- [Instruction] Move task-specific procedures to a skill or linked guide.
  - [Why] Agents load repository instructions even for tasks that never use those procedures.

- [Instruction] Keep temporary work details in the issue or plan.
  - [Why] Once the work ends, agents may still follow outdated instructions.

- [Instruction] Omit generic advice, history, and file inventories an agent can discover directly.
  - [Why] Repeating available facts uses the context needed for repository-specific decisions.

- [Instruction] Prefer a test, lint rule, or CI check for a requirement a tool can enforce.
  - [Why] A deterministic check catches regressions even when an agent overlooks an instruction.

## How to judge an instruction

- [Instruction] Identify the mistake each instruction prevents or the decision it changes.
  - [Why] A short reason lets the reader extend the rule to cases its author did not list.

- [Instruction] Check the facts in each instruction against the relevant repository revision.
  - [Why] An outdated path or procedure can break the next agent's work even when the instruction reads clearly.
  - [Example] Inspect manifests, scripts, CI, or contribution docs for the named path, CWD, command, or platform.

- [Instruction] When changing discovery, overrides, imports or symlinks, verify which files each supported client actually loads.
  - [Why] An instruction can remain in the repository even after the agent it governs stops loading it.
  - [Example] Use a fresh session in the intended working directory to check a changed loading path.

- [Instruction] Preserve local conventions unless they obscure or duplicate the instruction.
  - [Why] Familiar conventions reduce reading time, and unnecessary rules compete with the decisions that matter.

AI!: I would like to ensure this file has the good practices proposed by anthropic. I heard AGENTS.md should be generally an index. But use the web search on reliable sources. Double check if this is enough.
