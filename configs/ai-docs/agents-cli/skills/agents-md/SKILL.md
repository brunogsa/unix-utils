---
name: agents-md
description: "Create, revise, trim, or audit repository instructions in AGENTS.md or CLAUDE.md. Use when reviewing changes to those files or checking which instructions a coding agent loads."
---

# Repository instruction files

Keep durable repository guidance where the agents and people who need it will find it. Inspect the existing instructions, manifests, scripts, CI configuration, and contribution docs before proposing changes.

## What belongs in the file

- Put repository-wide constraints at the root. Scope package, platform, or subsystem rules to where they apply. Verify that each supported client can load the scoped rules from its actual working directory.

- Keep exact commands for important, non-obvious workflows. Include the working directory, required prerequisites, or side effects when they change how to run a command.

- Keep non-obvious constraints that affect implementation or verification. Name the supported platforms, the source of generated files, or the boundary that must hold when relevant.

- Give shared guidance one owner. Link to its source for detail. Use the repository's chosen direction for links between the README and agent instructions.

- Move task-specific procedures to a skill or a linked guide. Keep temporary work in the issue or plan. Omit generic advice, history, and file inventories the agent can discover directly.

- Prefer a test, lint rule, or CI check for a requirement a tool can enforce. Use prose to explain when to run it or why the constraint affects a decision.

## How to judge an instruction

- **Useful.** Identify the mistake it prevents or the decision it changes. Keep a short reason where it affects judgment.

- **Accurate.** Confirm paths, commands, working directories, and platform claims against the checkout. Run a focused check when it is safe and available. Distinguish checks run from claims verified by inspection.

- **Reachable.** Check how each supported client discovers root and nested instructions, overrides, imports, and symlinks. Confirm the actual loading path in a fresh session when changing it.

- **Maintainable.** Apply the existing local conventions. Break ties in favor of the smallest instruction set that preserves the behavior the repository needs.

For a review, report only actionable findings. Give the file and line, the relevant instruction or omission, the evidence, and the correction. For removals, cite the deleted line and explain what guidance becomes unreachable. Apply edits only when requested.

With `--auto`, use the supplied scope or default to the current repository. Resolve editorial choices with the rubric and report any checks that could not run.

Consult [client loading](references/client-loading.md) when adding or moving an instruction file, supporting another client, or investigating a loading problem. Consult [examples and evidence](references/examples-and-evidence.md) when deciding what belongs in an unfamiliar repository type or justifying a guideline.
