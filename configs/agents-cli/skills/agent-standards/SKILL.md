---
name: agent-standards
description: "Authoring an agent file under configs/agents-cli/agents/*.md -- six mandatory headings, frontmatter validation, and the shadow-file carve-out. Also load when a skill dispatches a subagent or writes an agent description."
user-invocable: false
instructions-budget: 32
---

# Agent Standards

These rules apply to agent files in `configs/agents-cli/agents/*.md` and to skills that dispatch agents.

Follow [skill-standards](../skill-standards/SKILL.md) when writing descriptions.

See [task standards](../task-standards/SKILL.md) for task categories and priorities.

- [Instruction] Use [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md) to dispatch agents. Specify the model if the agent has no file or the file sets no `model:`.
  - [Why] An unpinned agent would inherit the session's model and cost. The dispatch hook blocks that implicit choice.

## The six-heading contract

Every agent file uses these six `## ` headings in order unless it only changes settings for a built-in agent (a shadow file).

```
## Objective
## Inputs
## Sources and tools
## Procedure
## Boundaries
## Report format
```

- [Instruction] Include all six headings in every non-shadow agent file.
  - [Why] If a heading is optional, neither readers nor a checker can tell whether the author forgot it.

- [Instruction] Order the six headings exactly as listed above, with no heading repeated.
  - [Why] A checker can detect missing, repeated or misplaced headings in one pass.

- [Instruction] Give each heading non-empty content before the next heading or end of file.
  - [Why] An empty heading can pass a presence check while giving the caller no information.

- [Instruction] Use `## ` (h2) for each of the six headings, never `### ` or deeper.
  - [Why] Readers and scripts interpret a deeper heading as a subsection.

`~/unix-utils/configs/agents-cli/scripts/check-agent-contract.py <agents-directory>` validates frontmatter, heading order, heading level and non-empty content.

The `check-agent-contracts-before-stop.py` Stop hook checks each edited agent file. It blocks the session from ending if a file breaks a rule, catching problems before the next `performance-check` audit.

## Shadow-file carve-out

A shadow file changes only the settings of a built-in Claude Code agent such as `general-purpose` or `Explore`. It defines no new behavior.

- [Instruction] Give a shadow file exactly one heading, `## Shadows`. Under it, name the built-in agent and each setting the file overrides.
  - [Why] An invented Objective or Procedure would change the built-in agent's behavior.

- [Instruction] Never write placeholder Procedure/Objective content into a shadow file "just to pass the check."
  - [Why] The agent could follow the placeholder text the next time it runs and silently change its behavior.

- [Instruction] Use only `## Shadows` in a shadow file. Omit all six standard headings.
  - [Why] The six standard headings describe behavior that a shadow file inherits.

- [Example]
```
## Shadows

Shadows Claude Code's built-in `general-purpose` agent, overriding only
`maxTurns: 128` as a runaway-loop backstop - this is the single biggest
slice of subagent spend in usage telemetry and had no native turn cap.
```

## Frontmatter validation

- [Instruction] Match an agent file's frontmatter `name:` to its filename (without the `.md` extension).
  - [Why] A caller dispatching by filename may discover the mismatch only when the agent returns a different name.

- [Instruction] Give every agent file a non-empty frontmatter `description:`.
  - [Why] Without a description, the caller cannot tell whether the agent fits the task.

- [Instruction] Give every non-shadow agent file a frontmatter `model:` key.
  - [Why] `check-subagent-dispatch-policy.py` blocks agents from silently inheriting the session’s often costlier model.

- [Instruction] Give every non-shadow agent file a frontmatter `effort:` key.
  - [Why] The hook checks only the model. Without an explicit effort level, the agent inherits the session’s level.

- [Instruction] Exempt shadow files only from the `model:` and `effort:` frontmatter requirements. Still validate `name:` and `description:`.
  - [Why] A shadow file may need to inherit those settings to preserve the built-in behavior.

- [Instruction] Add `allowedModelOverrides:` only if fewer than half of the calls need a different model tier. List each override by family alias.
  - [Why] The hook permits every listed override, so each alias allows future calls at that model’s cost.

  - [Example] `tdd-green-coder.md` pins `model: sonnet` for ordinary tasks. It declares `allowedModelOverrides: opus` for `[Harness]` code changes that task standards route through the TDD chain.

- [Instruction] Use `allowedSubagents:` to list each `subagent_type` the agent may dispatch via `Agent`. Never grant unrestricted access by removing `Agent` from `disallowedTools` alone.
  - [Why] Removing `Agent` alone allows every subagent type. The list restricts dispatch to named types.

- [Instruction] Deny the request unless you can confirm that `allowedSubagents:` lists the requested `subagent_type`.
  - [Why] Accepting an ambiguous request could grant access to a type the author never approved.
  - [Example] The guard denies dispatch for an absent `subagent_type`, missing `tool_input.subagent_type`, empty list or unparseable value. It treats malformed `disallowedTools:` the same way.

- [Instruction] Set `cap-usd`, `cap-developer-minutes` or `cap-harness-minutes` only when you can measure the cost or time reliably. Each optional cap takes a positive number without a unit sign.
  - [Why] The cap checker rejects malformed values before an audit compares them.

  - [Example] `cap-usd` takes at most 2 decimals, and each minutes cap takes whole minutes.

  - [Example] Each minutes cap pairs with `cap-developer-minutes-runs` or `cap-harness-minutes-runs`. This positive integer counts the runs used to set the cap.

`check-agent-contract.py` checks these restrictions at build time. The Stop hook runs it automatically.

The checker flags empty `allowedSubagents:` lists and any `allowedSubagents:` declaration where `disallowedTools:` still contains `Agent`. Blocking `Agent` prevents every listed call.

`tdd-green-coder.md` allows `Explore` for searches and `custom-advisor` for consultations.

## Descriptions

- [Instruction] Describe the agent's purpose and when to dispatch it. Omit the list of internal steps.
  - [Why] Callers rely on the description alone to decide whether to dispatch.

  - [Example] A description that explains the procedure before saying when to use the agent passes frontmatter validation but breaks this rule.

- [Instruction] Limit non-shadow agent descriptions to 250 characters. Make exceptions only for safeguards callers must see before dispatch, such as a requirement to ask the user first.
  - [Why] Skill routing ignores text after 250 characters, but agent descriptions load in full.

  - [Example] A caller must see an ask-the-user-first rule before dispatch. The caller reads `## Boundaries` only after dispatch.

`check-agent-contract.py` enforces the limit except for shadow files. Their descriptions must match the built-in agents' descriptions to preserve routing.

Any other exception requires adding the agent to the script’s `DESC_BUDGET_EXEMPT` list with the reason beside its name.

- [Instruction] Name the data, file path or decision the caller must supply before dispatch.
  - [Why] If the caller misses a required input, the agent must stop or guess.

## Subagent dispatch

- [Instruction] Use the inputs the caller has already prepared for the agent.
  - [Why] If two agents fetch the same inputs separately, they may see different versions.

- [Instruction] Name the result the caller will receive in the agent's report format.
  - [Why] Naming the result lets the next task use it without reconstructing the agent’s work.

- [Instruction] In agent files and dispatch instructions, call skills through the operations they make public.
  - [Why] Callers can tell what a skill needs, returns and changes even if its scripts or references move.

- [Instruction] Give recurring, repeatable work its own agent type.
  - [Why] A separate report row lets you compare and budget costs that would otherwise count only toward the session total.

- [Instruction] Omit the model when dispatching a pinned agent so its `model:` setting applies.
  - [Why] Repeating the pin adds nothing and can cause the guard to reject the call when the pin changes.

  - [Example] `agent(subAgent=reviewer, …)` omits `model=` because the agent has a pin. `agent(subAgent=general-purpose, …, model=sonnet)` names the tier because the agent has no pin.

- [Instruction] Override an agent’s model only if its file lists the model in `allowedModelOverrides:` and the particular call needs that tier.
  - [Why] The guard permits only the pin and listed tiers. Using a costlier override by habit raises routine costs.

  - [Example] `agent(subAgent=tdd-green-coder, …)` uses the sonnet pin. The guard permits `agent(subAgent=tdd-green-coder, …, model=opus)` only because the file declares `allowedModelOverrides: opus`.

- [Instruction] State in each agent's file whether that agent may spawn a worker of its own.
  - [Why] `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` limits the chain to 4 levels. Each dispatch uses one level.

- [Instruction] Reserve second opinions from subagents for the orchestrator. The only exception lets workers consult `custom-advisor` under the shared consultation rule.
  - [Why] Workers can get read-only advice while the orchestrator remains responsible for reviewing the entire result.

- [Instruction] Assign each write to one agent and limit that agent to its assigned files.
  - [Why] Agents share a working tree and session. Overlapping writes can overwrite another agent's edits.
  - [Example] The agent writes its assigned files. The orchestrator owns publication and session-global state such as the tmux title.

- [Instruction] When a subagent saves a file, avoid reserved filename prefixes. Alternatively, have the orchestrator save the text the subagent returns.
  - [Why] Write intercepts .md names starting with report, findings, analysis or summary, regardless of case.
  - [Example] Write returns "return as text" without an error for `report_x.md`, `Findings.md`, `ANALYSIS.md`. It accepts other extensions (`.txt`, `.html`) and other prefixes (`verdict_`, `plan_`, `spec_`).

- [Instruction] Keep updates to the session tasklist with the orchestrator.
  - [Why] The orchestrator can record findings from each worker's report without losing concurrent updates.

## Waiting on a subagent

- [Instruction] Estimate how long the agent will take. Prefer checking once near the expected finish over monitoring it continuously.
  - [Why] Completion triggers a notification. Earlier polls can spend a turn just to confirm the agent is still running.
