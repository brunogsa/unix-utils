---
name: check-spec-and-plan
description: "Check a spec, a plan, or a paired spec and plan before human review. Run deterministic gates, return independent review criteria, or check coverage at handoff."
---

# Check a spec and plan

Accept the caller's document paths and review toggles. Return diagnostics and failed checks. The caller chooses whether to edit the documents through their editors.

Run the public harness command `~/unix-utils/configs/ai-docs/agents-cli/scripts/check-spec-and-plan.py` with one of these operations:

- `validate PLAN [SPEC]` runs the deterministic gates. `validate --spec-only SPEC` checks a spec before a plan exists.
- `coverage PLAN [SPEC]` checks test distribution and, when the caller supplies a spec, acceptance-criterion coverage.
  - Exit 0 means clean and 1 means drift, including drift alongside a failed check. Exit 2 means a check could not run and none found drift. Both checks emit diagnostics.
- `check-ac-coverage PLAN SPEC` checks only the links between acceptance criteria and designed tests.

## Self-review gates

Every plan passes every gate below before a human is asked to review it.

The gates split into two buckets: **deterministic** - a script or a renderer returns the verdict - and **judged**, where a fresh-context reviewer decides.

The judged bucket routes by artifact - `spec-reviewer` over a spec, `plan-reviewer` over a plan.

Run the deterministic bucket first with `scripts/check-deterministic-gates.py <plan> [<spec>]`, as often as needed; the judged bucket runs as few times as the caller accepts.

**Read [`references/self-review-checks.md`](references/self-review-checks.md) when you run these.**

It carries bucket membership, dispatch tiers, the qualitative-pass checklist, the artifact fixers, and what each check blocks.

Three toggles the caller resolves *before* the plan exists and persists to `<scratchpad>/sdd_<session_id>.json`.

Read the answers from that file when you reach the checks - never ask them here.

A caller may also resolve none of them and run the deterministic bucket plus the two always-on judged checks.

Treat all three as off in that case, and pass the runner no spec.

Name the three fields exactly `traces_to_ac`, `right_sized`, and `qualitative_pass`, so writer and reader never have to guess the same key.

- The first two switch off one formal check each - the last two rows of the table below.
- `qualitative_pass` switches off the qualitative pass's checklist, and only that - the artifact fixers and every always-on check run regardless.

Why: asking after the plan is written lets a check get waived because it failed, not because it never applied.

The formal checks run in sequence:

| Check | Run by | Catches | Toggle? |
|---|---|---|---|
| Every diagram renders | `check-mermaid-renders.py` | a diagram `mmdc` cannot parse | Always on |
| Every template section is written | `check-sections.py` | a dropped `## ` heading in either doc | Always on |
| Every AC has a test | `check-ac-coverage.py`, then `plan-reviewer` | AC↔Test Design coverage | Always on |
| Every AC has a verification row | `check-tac-verification.py` | a spec `### AC-<n>:` with no row in the plan's `## Verification per TAC` table, or that section missing | Always on |
| Every cited AC is its task's | `check-ac-task-consistency.py` | a Test Design row citing an AC its own task never declares | Always on |
| Every test has a task | `check-test-distribution.py` | Test Design↔per-task assignment | Always on |
| How would this break? | `check-coverage-checklists.py`, then `spec-reviewer` for specs or `plan-reviewer` for plans | checklist completeness + inversion sweep, merged | Always on |
| Every edge and failure item is covered | `check-ac-item-coverage.py` | an `**E<n>:**`/`**F<n>:**` item no AC's `**Covers:**` line cites and not marked `N/A - <reason>`, or a corner or failure AC citing no item | Always on |
| PR dependencies form a DAG | `/read-plan-tasks validate-prs` | cyclic, dangling, or duplicate PR-N label in the PR Breakdown | Always on |
| Task dependencies form a DAG | `/read-plan-tasks validate-tasks` | cyclic, dangling, or duplicate task id in the Task Breakdown | Always on |
| Task graph fits the PR order | `/read-plan-tasks validate-projection` | a code task in no PR or 2+ PRs, a `[Gate]`/`[Clarify]` task under a PR's `**Tasks**:`, an undefined task id in a PR, or a dependency on a non-ancestor PR's task | Always on |
| Every task file is in the files union | `check-files-union.py` | a task `Files (logical order)` path missing from the plan's `## Files to Create or Modify` union | Always on |
| Every line traces to an AC | `plan-reviewer` | machinery↔AC traceability | Toggle |
| Right-sized plan | `plan-reviewer` | scope vs. request, simplest design | Toggle |

No toggle removes an always-on check or the Test Design authoring requirement, including the two judged ones - "How would this break?" and the semantic half of "Every AC has a test".

A no-toggle run keeps both: it drops the qualitative pass and the two toggled checks, and runs those two over whatever the plan alone carries.

A toggled-off check or pass is omitted; self-review's output states what was skipped, by request or by mode, so the reviewer never wonders why.

### Iteration rounds and drift (conditional - load only when they fire)

- **Formal-check recovery loop** - on a blocking failure, fix the issue, then re-run only the check that failed.
  - Never re-run the whole block from the top; the others already passed over text the fix didn't touch.

- **Resolving spec/plan drift** - when the plan and the spec disagree, surface each conflict for the user before editing either doc.
  - Load [`references/resolving-drift.md`](references/resolving-drift.md) the moment a conflict first surfaces - any check, qualitative or formal; there is no fixed slot.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it: the steps above win; regenerate it when the flow changes.
