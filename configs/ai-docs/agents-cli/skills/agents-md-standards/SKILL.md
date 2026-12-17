---
name: agents-md-standards
description: "Load before creating or editing any AGENTS.md or CLAUDE.md, in any repo, including the global one and how agents discover them. For a report-only review, use agents-md-review."
instructions-budget: 16
---

# Repository instruction files

This is the authoring rubric for [agents-md-review](../agents-md-review/SKILL.md).

## Instruction format

- [Instruction] Load [instruct-why-pairs](../instruct-why-pairs/SKILL.md) before editing the global AGENTS.md.
  - [Why] The global file's rules are counted by marker against its instruction budget, so a rule written without one escapes the count.

- [Instruction] Write every repo's AGENTS.md or CLAUDE.md in plain prose without `[Instruction]`/`[Why]` markers, unix-utils and its companion repos included.
  - [Why] Markers exist to count rules against a budget, and no budget measures a repo file, so there they add noise and a format the repo's team never adopted.

## What belongs in the file

- [Instruction] Put repository-wide guidance at the root and scope package, platform, or subsystem rules to where they apply.
  - [Why] Guidance loaded outside its scope costs context and can lead an agent to apply the wrong rule.

- [Instruction] Document exact commands for important workflows an agent cannot discover from the repository.
  - [Why] A plausible substitute can exercise a different build or miss the project's checks.
  - [Example] Give the repository test runner's command, required CWD, and required services when the default command would test the wrong environment.

- [Instruction] Keep non-obvious constraints that affect implementation or verification.
  - [Why] Constraints known only to maintainers lead agents to infer defaults that may break the real workflow.
  - [Example] Supported platforms, the source of generated files, or a boundary a test must exercise.

- [Instruction] Link to the canonical source of shared guidance using the repository's link conventions.
  - [Why] Two authoritative copies diverge and leave the agent choosing which one governs the change.

- [Instruction] Move task-specific procedures to a skill or linked guide.
  - [Why] An evergreen instruction file is loaded for work that never uses those procedures.

- [Instruction] Keep temporary work details in the issue or plan.
  - [Why] Temporary state becomes stale guidance when the work ends.

- [Instruction] Omit generic advice, history, and file inventories an agent can discover directly.
  - [Why] Repeating available facts uses the context needed for repository-specific decisions.

- [Instruction] Prefer a test, lint rule, or CI check for a requirement a tool can enforce.
  - [Why] A deterministic check catches regressions even when an agent overlooks an instruction.

## How to judge an instruction

- [Instruction] Identify the mistake each instruction prevents or the decision it changes.
  - [Why] A short reason lets the reader extend the rule to cases its author did not list.

- [Instruction] Check instruction claims against the relevant repository revision.
  - [Why] An obsolete path or procedure can break a following agent's work even if the instruction reads clearly.
  - [Example] Inspect manifests, scripts, CI, or contribution docs for the named path, CWD, command, or platform.

- [Instruction] Verify each supported client's actual loading path when editing discovery, overrides, imports, or symlinks.
  - [Why] An instruction can remain in the tree while becoming invisible to the agent it governs.
  - [Example] Use a fresh session in the intended working directory to check a changed loading path.

- [Instruction] Preserve local conventions unless they obscure or duplicate the instruction.
  - [Why] Familiar conventions reduce reading time, and unnecessary rules compete with the decisions that matter.

- [Instruction] Consult [client loading](references/client-loading.md) when adding or moving an instruction file, supporting another client, or investigating a loading problem.
  - [Why] Clients resolve instruction files differently.

- [Instruction] Consult [examples and evidence](references/examples-and-evidence.md) when deciding what belongs in an unfamiliar repository type or justifying a guideline.
  - [Why] The examples record the evidence behind the repository-specific choices.
