---
name: agent-standards
description: "Use when writing or reviewing agent definitions, agent descriptions or skills that dispatch subagents. Covers the shared Markdown contract, built-in overrides and client-specific checks."
user-invocable: false
instructions-budget: 32
---

# Agent standards

Edit shared definitions in `configs/agents-cli/agents/*.md`. Run `scripts/check-agent-contract.py agents` from `configs/agents-cli/` after editing. The checker validates the source file. Each client applies its own runtime controls.

Use [skill standards](../skill-standards/SKILL.md) for descriptions and [task standards](../task-standards/SKILL.md) for task categories and priorities.

Read only the relevant client notes when changing client settings or investigating runtime behavior.

- [Claude Code](references/claude-code.md) covers built-in overrides, tool permissions, dispatch hooks and file writes.
- [Codex](references/codex.md) covers native definitions, generated files, model mapping and permission gaps.

## Shared definitions

Every agent that defines behavior uses these sections.

```markdown
## Objective
## Inputs
## Sources and tools
## Procedure
## Boundaries
## Report format
```

- [Instruction] Include each heading once, at level two, in the order shown.
  - [Why] Callers and the checker need to distinguish the six sections from their subsections.

- [Instruction] Give each section content before the next heading or the end of the file.
  - [Why] A heading alone tells the agent nothing about its work.

- [Instruction] If a file only overrides built-in settings, use a single `## Shadows` heading. Name the built-in agent and each override. Omit the six sections and any placeholder instructions.
  - [Why] A shadow file inherits behavior. Even a placeholder procedure can change what the agent does.

## Frontmatter

- [Instruction] Match `name` to the filename without `.md` and supply a nonempty `description`, including for shadow files.
  - [Why] Callers select an agent by its description and dispatch it by name.

- [Instruction] Set both `model` and `effort` unless the file shadows a built-in agent.
  - [Why] Inheriting the session's settings can raise the cost of routine work. A built-in agent may need those defaults.

- [Instruction] Declare `allowedModelOverrides` only when fewer than half the calls need another tier. List each permitted family alias.
  - [Why] Each alias authorizes future calls at that tier's cost.

- [Instruction] Set [cost and time caps](../../formats/frontmatter-caps.md) only for measurements you can collect reliably.
  - [Why] False alarms make real overruns harder to spot.

## Descriptions

- [Instruction] Describe the agent's purpose, when to dispatch it and what data, path or decision the caller must supply. Keep internal steps in the procedure.
  - [Why] Callers must choose an agent and prepare its inputs before reading its procedure.

- [Instruction] Limit non-shadow descriptions to 250 characters. Shadow files must match the built-in description even when it exceeds that limit.
  - [Why] Short descriptions reduce the text callers read. A changed built-in description can alter routing.

- [Instruction] Exceed the limit for other agents only for a safeguard callers must see before dispatch. Record the exception and reason in `DESC_BUDGET_EXEMPT` in [the checker](../../scripts/check-agent-contract.py).
  - [Why] A requirement to ask the user first comes too late if it appears only in the agent's boundaries.

## Delegation and permissions

- [Instruction] Give recurring, repeatable work its own agent type.
  - [Why] A separate report row lets you measure and budget its cost.

- [Instruction] State whether the agent may delegate. List each permitted child type in `allowedSubagents` when granting access. Keep the list nonempty and compatible with the tool restrictions.
  - [Why] Enabling a dispatch tool alone can expose every agent. Denying it blocks even the listed agents.

- [Instruction] Refuse nested dispatch unless you can verify the caller's permission and the requested type against its list. Treat missing, ambiguous or malformed permissions as a denial.
  - [Why] A client can accept the source file without enforcing its restrictions.

- [Instruction] Reserve second opinions for the orchestrator. Workers may consult `custom-advisor` only under the shared consultation rule.
  - [Why] Workers can get read-only advice while the orchestrator remains responsible for reviewing the whole result.

## Dispatch and handoff

Before each specialist operation, follow the [operation checks](references/operations.md) to verify client limits and record the cost of each call.

Use [dispatch-and-verify-agent](../dispatch-and-verify-agent/SKILL.md) for one assignment and [swarm](../swarm/SKILL.md) to coordinate multiple workers.

- [Instruction] Specify a model when the agent has no definition or no model pin. Otherwise omit it to use the pin.
  - [Why] An implicit choice can inherit a costlier model. Repeating a pin can leave calls out of date.

- [Instruction] Override a pin only when the call needs a tier listed in `allowedModelOverrides`.
  - [Why] Routine overrides defeat the cost limit set by the pin.

- [Instruction] Use the inputs the caller prepared.
  - [Why] Fetching them again can give agents different versions.

- [Instruction] Call skills through their public operations in agent files and dispatch instructions.
  - [Why] Callers can keep using the operation when its scripts or references move.

- [Instruction] Assign each write to one agent and limit that agent to its assigned files.
  - [Why] Concurrent writers can overwrite each other's edits in a shared working tree.

- [Instruction] Keep publication, session state and tasklist updates with the orchestrator.
  - [Why] The orchestrator can combine worker reports without losing concurrent updates.

- [Instruction] Name the result in the report format. Avoid filenames the client intercepts. If the worker cannot save the file, return the text for the orchestrator to save.
  - [Why] The caller needs the result even when a write appears to succeed without creating a file.

- [Instruction] Estimate the agent's finish time. If you need to check progress, check near that time.
  - [Why] Completion notifications usually make repeated polling unnecessary.
