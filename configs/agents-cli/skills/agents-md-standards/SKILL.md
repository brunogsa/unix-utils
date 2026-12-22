---
name: agents-md-standards
description: "Use when writing or editing AGENTS.md or CLAUDE.md, including global instructions and file discovery. Choose what to include, where it belongs and how to verify it. For a review, use agents-md-review."
instructions-budget: 16
---

# Instructions for coding agents

The root file gives readers the rules and commands they need for everyday work and points them to details for specific tasks.

[agents-md-review](../agents-md-review/SKILL.md) uses these rules to review instruction files.

AI!: bro, wtf. Initially it feels this below can be removed.

[Client loading](references/client-loading.md) explains which file wins when you move instructions, add a client or investigate a rule the agent missed.

AI!: The bullet below does not help me understand what is this about and why is this important

[Examples and evidence](references/examples-and-evidence.md) show when a command, directory or link prevents a mistake. Use them to decide what earns space in the root file.

## Global and repository rules

- [Instruction] Use [instruction and reason pairs](../instruct-why-pairs/SKILL.md) when editing the global `AGENTS.md`.
  - [Why] The personal budget counts each marked instruction once.

AI!: I think saying "in plain prose" can be misleading, or at least inacurate. The point here is that we should FORBID instruct-why-pairs in repos AGENTS.md, since that is a personal mechanism for controlling performance budgets.

- [Instruction] Never use `[Instruction]` and `[Why]` pairs in a repository's `AGENTS.md` or `CLAUDE.md`, including unix-utils and its companion repos.
  - [Why] These markers measure personal instruction budgets. Repository files follow the team's conventions.

AI!: This file needs to be unslopped and brofied.

- [Instruction] Keep rules that apply across the repository at the root. Put package or platform rules where they apply.
  - [Why] A command that works in one package can break another.

- [Instruction] Follow the team's conventions unless they hide a rule or repeat it.
  - [Why] Familiar headings and lists help readers find the guidance they need.

## What to keep in view

AI!: I think saying "agent cannot discover" can limit it wrongly. Even when agents can discover that, an index is sometimes helpful, even if via a link/reference.

- [Instruction] Give the exact commands readers need for common builds, tests and checks.
  - [Why] A guessed command can run the wrong checks.

  - [Example] For a test that needs a database, include the command, working directory and required service.

- [Instruction] State constraints that change how readers implement or verify a change.
  - [Why] The default approach can appear to work while missing a requirement.

  - [Example] Name the supported platforms, the source of generated files or the boundary an integration test must exercise.

## Where to find details

- [Instruction] Index the few directories, workflows and guides that help readers choose where to start, even when a search could find them.
  - [Why] Search can find several plausible paths without telling readers which one the team uses.

- [Instruction] Use the repository's link style to point to the source the team maintains. Say when to open it.
  - [Why] Links let readers choose when to load details. Claude Code loads imported text with the file that imports it.

- [Instruction] Put procedures for specific tasks in a skill or linked guide.
  - [Why] Most tasks need no details about releases, migrations or other occasional work.

## What to leave out

- [Instruction] Keep temporary decisions in the issue or plan.
  - [Why] An agent might follow a workaround long after the task ends.

- [Instruction] Skip generic advice, project history and exhaustive file lists.
  - [Why] They make the few decisions that depend on this repository harder to find.

- [Instruction] Prefer a test, lint rule or CI check when a tool can enforce the requirement.
  - [Why] The check catches violations even when an agent misses the rule.

## How to verify the guidance

- [Instruction] Compare rules that load together and resolve conflicts across scopes.
  - [Why] A package rule can contradict the root file even when each reads clearly on its own.

- [Instruction] Identify the mistake each instruction prevents or the decision it changes.
  - [Why] A concrete reason helps readers apply the rule to unfamiliar cases.

- [Instruction] Check each claim against the revision under review.
  - [Why] A stale command can fail or silently skip work.

  - [Example] Compare commands, paths and platform requirements with manifests, scripts and CI.

- [Instruction] After changing discovery, overrides, imports or symlinks, verify what each supported client loads.
  - [Why] A file can still exist after the client stops reading it.

  - [Example] Start fresh sessions at the root and in the affected package. Check which instructions each session receives.

AI!: I would like to ensure this file has the good practices proposed by anthropic. I heard AGENTS.md should be generally an index. But use the web search on reliable sources. Double check if this is enough.
