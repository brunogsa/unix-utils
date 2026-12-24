---
name: check-spec-and-plan
description: "Check a spec, a plan, or a paired spec and plan before human review. Run deterministic gates, return independent review criteria, or check coverage at handoff."
---

# Check a spec and plan

Use the document paths and review settings the caller provides. Report what went wrong and which checks failed. The caller decides whether to have the editors revise the documents.

Before any standalone or paired check, run the [public document extractor](../../scripts/extract-public-document.py) on each local document. Save stdout to fresh scratchpad copies with the original filenames. Stop on failure.

Validate, render and review only the public copies. Refresh them after edits. Editors apply fixes to the originals above the private record.

For decision coverage, give the plan reviewer the approved interview briefs separately as private context. If the only copy is inside the original plan, supply that path solely to read its [private interview record](../../formats/document-sources.md#local-interview-record). Keep it out of public copies and reports.

Run `~/unix-utils/configs/agents-cli/scripts/check-spec-and-plan.py` with one of the following operations.

- `validate PLAN [SPEC]` runs the automated checks. `validate --spec-only SPEC` checks a spec before a plan exists.
- `coverage PLAN [SPEC]` checks test distribution and, when the caller supplies a spec, acceptance-criterion coverage.
  - Exit 0 means all checks passed. Exit 1 means a mismatch, even if another check failed. Exit 2 means a check could not run and none found a mismatch.

  Both checks report diagnostics.

- `check-ac-coverage PLAN SPEC` checks only the links between acceptance criteria and designed tests.

## Self-review gates

Before asking a human to review a spec or plan, make sure it passes every applicable gate below.

Scripts or renderers decide **deterministic** checks. For **judged** checks, use a reviewer who has not seen the conversation.

Dispatch `spec-reviewer` for a spec and `plan-reviewer` for a plan.

Run the [gate runner](scripts/check-deterministic-gates.py) with `scripts/check-deterministic-gates.py <plan> [<spec>]` first. Repeat deterministic checks as needed. Run judged checks as few times as the caller accepts.

**Read [`references/self-review-checks.md`](references/self-review-checks.md) when you run these.**

It explains which checks to run, how to assign them, what the qualitative checklist covers, who fixes broken artifacts and what blocks approval.

The caller chooses three review settings *before* writing the plan and saves the answers in `<scratchpad>/sdd_<session_id>.json`.

Read the answers from that file when running checks. Never ask again here.

If the caller leaves all toggles unset, skip the three optional checks. Run every mandatory check on each supplied document and all applicable checks on the pair.

Use the exact field names `traces_to_ac`, `right_sized`, and `qualitative_pass` so the writer and reader agree on the keys.

- The first two control one formal check each, listed in the final two rows below.
- `qualitative_pass` controls only the qualitative checklist. Always run the tools that repair artifacts and every mandatory check.

Deciding before work begins prevents waiving an applicable check just because it failed.

For unresolved items, see the [open question checker](scripts/check-open-questions.py). The [criterion reference checker](scripts/check-ac-references.py) validates citations.

For parsing issues, see the [criterion grammar](scripts/criterion_grammar.py), [plan criteria](scripts/plan_criteria.py), [document helpers](scripts/) and [tests](scripts/tests/).

Run the formal checks in this order.

| Check | Run by | Catches | Toggle? |
|---|---|---|---|
| Every diagram renders | [`check-mermaid-renders.py`](scripts/check-mermaid-renders.py) | a diagram `mmdc` cannot parse | Always on |
| Each document stands alone | [`check-document-links.py`](scripts/check-document-links.py), then a fresh reviewer | local links, unpinned files, inaccessible sources or missing context under the [source rules](../../formats/document-sources.md) | Always on |
| Every template section is written | [`check-sections.py`](scripts/check-sections.py) | a dropped heading, misplaced Glossary or missing leading Mermaid diagram in the design sections or Context Diagram (unless N/A applies) | Always on |
| PR and task entries match the plan format | [`check-plan-entries.py`](scripts/check-plan-entries.py) | missing fields, malformed disclosures, oversized task paragraphs or wrong link targets | Always on for plans |
| Every criterion entry is well formed | [`check-tac-shape.py`](scripts/check-tac-shape.py) | invalid title, block layout or scores, repeated criterion number or more than 64 UTACs in specs or DTACs in plans | Always on |
| Proofs are readable and sufficient | `spec-reviewer` or `plan-reviewer` | missing score legend, unclear artifact or observation, planned score below required, or actual score in a spec or plan | Always on |
| Every section stays within its limits | [`check-section-limits.py`](scripts/check-section-limits.py) | a section over its limits, a Glossary over eight entries, or an invalid Extended Glossary link or section | Always on |
| Each document fits its page limits | [`count-doc-length.py`](../../scripts/count-doc-length.py) | a spec or plan over either [Markdown source limit](../doc-standards/SKILL.md), or a flagged details block | Always on |
| Every criterion has a test | [`check-ac-coverage.py`](scripts/check-ac-coverage.py), then `plan-reviewer` | a plan criterion with no test under Automated tests and no review check under Proofs, or a spec UTAC the plan does not copy verbatim | Always on |
| Every decision has delivery coverage | `plan-reviewer` | missing or superficial [decision-to-criterion coverage](../../formats/plan/references/plan-writing.md#testable-acceptance-criteria) against the interview and spec | Always on |
| Every cited criterion is its task's | [`check-ac-task-consistency.py`](scripts/check-ac-task-consistency.py) | a test whose `// T<n>` task omits its criterion, or a PR coverage list that differs from what its tasks' tests cover | Always on |
| Every test has a task | [`check-test-distribution.py`](scripts/check-test-distribution.py) | a test under Automated tests whose `// T<n>` tag names no task in Task Breakdown | Always on |
| How would this break? | [`check-coverage-checklists.py`](scripts/check-coverage-checklists.py), then `spec-reviewer` for specs or `plan-reviewer` for plans | incomplete checklists or missing ways each criterion could fail in production | Always on |
| Criterion groups and item coverage are valid | [`check-ac-item-coverage.py`](scripts/check-ac-item-coverage.py) on each supplied doc | missing, misplaced or malformed groups, invalid `None`, duplicate inventory IDs, or missing or invalid criterion coverage | Always on |
| PR dependencies form a DAG | `/read-plan-tasks validate-prs` | dependency cycles, references to missing PRs or duplicate PR-N labels in PR Breakdown | Always on |
| Task dependencies form a DAG | `/read-plan-tasks validate-tasks` | dependency cycles, references to missing tasks or duplicate task IDs in Task Breakdown | Always on |
| Task graph fits the PR order | `/read-plan-tasks validate-projection` | a code task in no PR or 2+ PRs, a `[Gate]`/`[Clarify]` task under a PR's `**Tasks**:`, an undefined task id in a PR, or a dependency on a non-ancestor PR's task | Always on |
| Every task file is in the files union | [`check-files-union.py`](scripts/check-files-union.py) | a path from a task's `Files (logical order)` missing from the plan's combined `## Files to Create or Modify` list | Always on |
| Every line traces to a criterion | `plan-reviewer` | implementation details with no supporting criterion or requirement | Toggle |
| Right-sized plan | `plan-reviewer` | unnecessary work or a design more complex than the request requires | Toggle |

Always require the Automated tests tree and every mandatory check. These include "How would this break?" and checking whether each test actually proves its criterion under "Every criterion has a test".

Omit disabled checks and passes. Report which ones you skipped and whether the request or mode disabled them.

### Iteration rounds and drift (conditional - load only when they fire)

- **Formal-check recovery loop**. Fix each blocking failure and rerun only the failed check.
  - Route missing or misplaced diagrams to their document editor (spec or plan). Route render failures to the mermaid fixer.
  - Avoid restarting the whole sequence. The other checks already passed on unchanged text.
  - Send all failures from one run to the editor together. Stop at the caller's round limit and report remaining failures. Follow the Review loops rules in [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).

- **Resolving spec/plan drift**. Show the user each conflict between the plan and spec before editing either document.
  - Load [`references/resolving-drift.md`](references/resolving-drift.md) as soon as any qualitative or formal check reveals a conflict.

## Flowchart (human-facing)

The steps above define the workflow. Regenerate [`assets/flowchart.md`](assets/flowchart.md) for human readers whenever the workflow changes. Skip loading it during execution.
