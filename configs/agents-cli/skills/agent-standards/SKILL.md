---
name: agent-standards
description: "Authoring an agent file under configs/agents-cli/agents/*.md -- six mandatory headings, frontmatter validation, and the shadow-file carve-out. Also load when a skill dispatches a subagent or writes an agent description."
user-invocable: false
instructions-budget: 32
---

# Agent Standards

These rules apply to agent files in `configs/agents-cli/agents/*.md` and to skills that dispatch agents.

## The six-heading contract

Every non-shadow agent file uses the following six `## ` headings in order.

```
## Objective
## Inputs
## Sources and tools
## Procedure
## Boundaries
## Report format
```

- [Instruction] Include all six headings in every non-shadow agent file.
  - [Why] An optional heading makes a forgotten section indistinguishable from a deliberate omission, even to a checker.

- [Instruction] Order the six headings exactly as listed above, with no heading repeated.
  - [Why] A checker can detect missing, repeated or misplaced headings in one pass.

- [Instruction] Give each heading non-empty content before the next heading or end of file.
  - [Why] An empty heading can pass a presence check while giving the caller no information.

- [Instruction] Use `## ` (h2) for each of the six headings, never `### ` or deeper.
  - [Why] Readers and scripts interpret a deeper heading as a subsection.

`~/unix-utils/configs/agents-cli/scripts/check-agent-contract.py <agents-directory>` validates frontmatter, heading order, heading level and non-empty content.

The `check-agent-contracts-before-stop.py` Stop gate checks each edited agent file. It blocks the session from stopping on a violation, so detection need not wait for the next `performance-check` audit.

## Shadow-file carve-out

A shadow file only pins settings on a built-in Claude Code agent such as `general-purpose` or `Explore`. It defines no new behavior.

- [Instruction] Give a shadow file exactly one heading, `## Shadows`, naming the built-in it shadows and each setting it overrides.
  - [Why] An invented Objective or Procedure would change the built-in agent's behavior.

- [Instruction] Never write placeholder Procedure/Objective content into a shadow file "just to pass the check."
  - [Why] A future dispatch could follow the placeholder text and silently change how the built-in agent works.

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
  - [Why] An empty or missing description leaves the dispatching caller no way to decide whether this agent fits the task.

- [Instruction] Give every non-shadow agent file a frontmatter `model:` key.
  - [Why] `check-subagent-dispatch-policy.py` blocks implicit inheritance of the session's often costlier model.

- [Instruction] Give every non-shadow agent file a frontmatter `effort:` key.
  - [Why] The dispatch hook checks only the model. An agent without an effort pin silently inherits the session's tier.

- [Instruction] Exempt shadow files only from the `model:` and `effort:` frontmatter requirements. Still validate `name:` and `description:`.
  - [Why] A shadow file may need to inherit those settings to preserve the built-in behavior.

- [Instruction] Add `allowedModelOverrides:` only when a minority of dispatches need a different tier. List each override by family alias.
  - [Why] The dispatch hook permits every listed override, so each alias authorizes future spend.

  - [Example] `tdd-green-coder.md` pins `model: sonnet` for ordinary tasks. It declares `allowedModelOverrides: opus` for `[Harness]` code changes that [task standards](../task-standards/SKILL.md) route through the TDD chain.

- [Instruction] Use `allowedSubagents:` to list each `subagent_type` the agent may dispatch via `Agent`. Never grant unrestricted access by removing `Agent` from `disallowedTools` alone.
  - [Why] Removing `Agent` alone allows every subagent type. The list restricts dispatch to named types.

- [Instruction] Treat `allowedSubagents:` as fail-closed. Deny dispatch unless you can confirm the requested `subagent_type` appears in the list.
  - [Why] Accepting an ambiguous request could grant access to a type the author never approved.
  - [Example] The guard denies dispatch for an absent `subagent_type`, missing `tool_input.subagent_type`, empty list or unparseable value. It treats malformed `disallowedTools:` the same way.

- [Instruction] Declare a cap only where it can be measured reliably, in the optional keys `cap-usd`, `cap-developer-minutes` and `cap-harness-minutes`, each a positive number with no unit sign.
  - [Why] The cap checker rejects malformed values before an audit compares them.

  - [Example] `cap-usd` takes at most 2 decimals, and each minutes cap takes whole minutes.

  - [Example] Each minutes cap pairs with `cap-developer-minutes-runs` or `cap-harness-minutes-runs`. This positive integer counts the runs used to set the cap.

`check-agent-contract.py` checks these restrictions at build time. The Stop hook runs it automatically.

It flags empty `allowedSubagents:` lists and any `allowedSubagents:` declaration where `disallowedTools:` still contains `Agent`. Blocking `Agent` prevents every listed dispatch.

`tdd-green-coder.md` allows `Explore` for searches and `custom-advisor` for consultations.

## Descriptions

Use [skill-standards](../skill-standards/SKILL.md) for description authoring.

- [Instruction] Describe the agent's purpose and when to dispatch it. Omit the list of internal steps.
  - [Why] Callers rely on the description alone to decide whether to dispatch.

  - [Example] A non-empty description that buries its trigger behind procedure passes frontmatter validation but fails this rule.

- [Instruction] Limit non-shadow agent descriptions to 250 characters. Exempt only safeguards callers must read before dispatch, such as an ask-the-user-first rule.
  - [Why] Skill routing ignores text after 250 characters, but agent descriptions load in full.

  - [Example] A caller must see an ask-the-user-first rule before dispatch. The caller reads `## Boundaries` only after dispatch.

`check-agent-contract.py` enforces the limit except for shadow files. Their descriptions must match the built-in agents' descriptions to preserve routing.

Any other exemption is a deliberate edit to that script's `DESC_BUDGET_EXEMPT` list, with its reason written beside the name.

- [Instruction] Name the data, file path or decision the caller must supply before dispatch.
  - [Why] If the caller misses a required input, the agent must stop or guess.

## Subagent dispatch

- [Instruction] Accept the caller's prepared inputs in the agent handoff.
  - [Why] Refetching shared inputs can give two agents different snapshots of the same work.

- [Instruction] Name the result the caller will receive in the agent's report format.
  - [Why] The next task can consume an explicit result without reconstructing the agent's work.

- [Instruction] Call skills from agents and dispatch instructions through their public operations.
  - [Why] Inputs, outputs, and write effects stay clear even when the provider reorganizes its scripts or references.

- [Instruction] Give recurring, repeatable work its own agent type.
  - [Why] A separate report row lets you budget and compare costs that inline work adds to session totals.

- [Instruction] Name the model when dispatching to an agent with no file or no `model:` pin, using [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md) for dispatch.
  - [Why] An unpinned agent would inherit the session's model and cost. The dispatch hook blocks that implicit choice.

- [Instruction] Omit the model when dispatching a pinned agent so its `model:` setting applies.
  - [Why] Repeating the pin adds nothing and can cause the guard to reject the call when the pin changes.

  - [Example] `agent(subAgent=reviewer, …)` omits `model=` because the agent has a pin. `agent(subAgent=general-purpose, …, model=sonnet)` names the tier because the agent has no pin.

- [Instruction] Name a model on a dispatch to a pinned agent type only when that file's `allowedModelOverrides:` lists it, and only for the dispatch that needs the other tier.
  - [Why] The guard permits only the pin and listed tiers. Using a costlier override by habit raises routine costs.

  - [Example] `agent(subAgent=tdd-green-coder, …)` uses the sonnet pin. The guard permits `agent(subAgent=tdd-green-coder, …, model=opus)` only because the file declares `allowedModelOverrides: opus`.

- [Instruction] State in each agent's file whether that agent may spawn a worker of its own.
  - [Why] `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` limits the chain to 4 levels. Each dispatch uses one level.

- [Instruction] Reserve subagent second opinions for the orchestrator, except that workers may consult `custom-advisor` under the shared consultation rule.
  - [Why] Read-only advice helps a worker mid-task while the orchestrator still owns whole-artifact review.

- [Instruction] Assign each write to one agent and limit that agent to its assigned files.
  - [Why] Agents share a working tree and session. Overlapping writes can overwrite another agent's edits.
  - [Example] The agent writes its assigned files. The orchestrator owns publication and session-global state such as the tmux title.

- [Instruction] Choose a basename outside the reserved stems for artifacts a subagent saves. Alternatively, have the orchestrator save the text the subagent returns.
  - [Why] Write intercepts .md names starting with report, findings, analysis or summary, regardless of case.
  - [Example] Interception raises no error and substitutes a "return as text" message. Blocked: `report_x.md`, `Findings.md`, `ANALYSIS.md`. Allowed: other extensions (`.txt`, `.html`), non-reserved stems (`verdict_`, `plan_`, `spec_`).

- [Instruction] Keep updates to the session tasklist with the orchestrator.
  - [Why] The orchestrator can record findings from each worker's report without losing concurrent updates.

## Waiting on a subagent

- [Instruction] Time checks to the expected duration. Prefer a single check near the expected finish over continuous monitoring.
  - [Why] Completion triggers a notification. Earlier polls can spend a turn just to confirm the agent is still running.
