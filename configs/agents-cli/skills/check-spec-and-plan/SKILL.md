---
name: check-spec-and-plan
description: "Check a spec, a plan, or a paired spec and plan before human review. Run deterministic gates, return independent review criteria, or check coverage at handoff."
---

# Check a spec and plan

Accept the caller's document paths and review toggles. Return diagnostics and failed checks. The caller chooses whether to edit the documents through their editors.

Run `~/unix-utils/configs/agents-cli/scripts/check-spec-and-plan.py` with one of the following operations.

- `validate PLAN [SPEC]` runs the deterministic gates. `validate --spec-only SPEC` checks a spec before a plan exists.
- `coverage PLAN [SPEC]` checks test distribution and, when the caller supplies a spec, acceptance-criterion coverage.
  - Exit 0 means clean and 1 means drift, including drift alongside a failed check. Exit 2 means a check could not run and none found drift. Both checks emit diagnostics.

- `check-ac-coverage PLAN SPEC` checks only the links between acceptance criteria and designed tests.

## Self-review gates

Before asking a human to review a plan, make sure it passes every applicable gate below.

Scripts or renderers decide **deterministic** checks. A reviewer with fresh context decides **judged** checks.

Dispatch `spec-reviewer` for a spec and `plan-reviewer` for a plan.

Run `scripts/check-deterministic-gates.py <plan> [<spec>]` first. Repeat deterministic checks as needed. Run judged checks as few times as the caller accepts.

**Read [`references/self-review-checks.md`](references/self-review-checks.md) when you run these.**

It lists the checks by type, dispatch tiers, qualitative checklist, artifact fixers and blocking conditions.

The caller resolves three toggles *before* writing the plan and saves the answers in `<scratchpad>/sdd_<session_id>.json`.

Read the answers from that file when running checks. Never ask again here.

A caller may leave all toggles unset and run deterministic checks plus the two always-on judged checks.

Treat all three as off in that case, and pass the runner no spec.

Use the exact field names `traces_to_ac`, `right_sized`, and `qualitative_pass` so the writer and reader agree on the keys.

- The first two control one formal check each, listed in the final two rows below.
- `qualitative_pass` controls only the qualitative checklist. Always run the artifact fixers and every always-on check.

Deciding before work begins prevents waiving an applicable check just because it failed.

The formal checks run in sequence:

| Check | Run by | Catches | Toggle? |
|---|---|---|---|
| Every diagram renders | `check-mermaid-renders.py` | a diagram `mmdc` cannot parse | Always on |
| Every template section is written | `check-sections.py` | a dropped heading, misplaced Glossary or missing leading Mermaid diagram in the design sections or Context Diagram (unless N/A applies) | Always on |
| Every criterion entry is well formed | `check-tac-shape.py` | missing title or closed blocks (Scenario, Automated tests for plans, Proofs); malformed proof item or scores, reused criterion number, or more than 64 criteria | Always on |
| Proofs are readable and sufficient | `spec-reviewer` or `plan-reviewer` | missing score legend, unclear artifact or observation, planned score below required, or actual score in a spec or plan | Always on |
| Every section stays within its limits | `check-section-limits.py` | a section over its limits, a Glossary over eight entries, or an invalid Extended Glossary link or section | Always on |
| Every criterion has a test | `check-ac-coverage.py`, then `plan-reviewer` | a plan criterion entry with no Automated tests leaf and no review check in its Proofs tree, or a spec UTAC the plan does not copy verbatim | Always on |
| Every cited criterion is its task's | `check-ac-task-consistency.py` | a test leaf whose `// T<n>` task never declares its criterion, or a PR coverage list that differs from its tasks' test leaves | Always on |
| Every test has a task | `check-test-distribution.py` | an Automated tests leaf whose `// T<n>` tag names no Task Breakdown task | Always on |
| How would this break? | `check-coverage-checklists.py`, then `spec-reviewer` for specs or `plan-reviewer` for plans | checklist completeness + inversion sweep, merged | Always on |
| Criterion groups and item coverage are valid | `check-ac-item-coverage.py` on each supplied doc | missing, misplaced or malformed groups, invalid `None`, duplicate inventory IDs, or missing or invalid criterion coverage | Always on |
| PR dependencies form a DAG | `/read-plan-tasks validate-prs` | cyclic, dangling, or duplicate PR-N label in the PR Breakdown | Always on |
| Task dependencies form a DAG | `/read-plan-tasks validate-tasks` | cyclic, dangling, or duplicate task id in the Task Breakdown | Always on |
| Task graph fits the PR order | `/read-plan-tasks validate-projection` | a code task in no PR or 2+ PRs, a `[Gate]`/`[Clarify]` task under a PR's `**Tasks**:`, an undefined task id in a PR, or a dependency on a non-ancestor PR's task | Always on |
| Every task file is in the files union | `check-files-union.py` | a task `Files (logical order)` path missing from the plan's `## Files to Create or Modify` union | Always on |
| Every line traces to a criterion | `plan-reviewer` | machinery↔criterion traceability | Toggle |
| Right-sized plan | `plan-reviewer` | scope vs. request, simplest design | Toggle |

Always require the Automated tests tree and every always-on check. These include "How would this break?" and the semantic half of "Every criterion has a test".

Without toggles, run both judged checks on the plan alone. Skip the qualitative pass and both optional checks.

Omit disabled checks and passes. Report which ones you skipped and whether the request or mode disabled them.

### Iteration rounds and drift (conditional - load only when they fire)

- **Formal-check recovery loop**. Fix each blocking failure and rerun only the failed check.
  - Route missing or misplaced diagrams to their document editor (spec or plan). Route render failures to the mermaid fixer.
  - Avoid restarting the whole sequence. The other checks already passed on unchanged text.
  - Send every failure of one run to the editor in one dispatch, and stop at the caller's round cap with the remaining failures reported, per the Review loops rules in [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).

- **Resolving spec/plan drift**. Show the user each conflict between the plan and spec before editing either document.
  - Load [`references/resolving-drift.md`](references/resolving-drift.md) as soon as any qualitative or formal check reveals a conflict.

## Flowchart (human-facing)

The steps above define the workflow. Regenerate [`assets/flowchart.md`](assets/flowchart.md) for human readers whenever the workflow changes. Skip loading it during execution.
