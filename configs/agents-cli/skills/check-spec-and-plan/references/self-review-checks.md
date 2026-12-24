# Self-review checks

## Who checks what

The [offline link check](../scripts/check-document-links.py) checks destination syntax only.

Before comparing documents, have the fresh reviewer read each in isolation and apply [the source rules](../../../formats/document-sources.md). Verify internal anchors, published lines and public URLs. Reject dependencies on a checkout, scratchpad or companion file even in plain prose.

**Deterministic checks** run in scripts or renderers.

- Checks include `scripts/check-mermaid-renders.py`, density, `check-hard-wrap.py`, `scripts/check-sections.py`, `scripts/check-test-distribution.py`.
  - [`count-doc-length.py`](../../../scripts/count-doc-length.py) enforces core and total page limits.
  - `scripts/check-ac-item-coverage.py` blocks invalid criterion groups or inventory coverage references.
  - `/read-plan-tasks validate-prs`, `/read-plan-tasks validate-tasks`, `/read-plan-tasks validate-projection`, `scripts/check-files-union.py`, `check-ac-task-consistency.py`, `check-ac-references.py`.
  - With a spec, include `check-ac-coverage.py`, `check-coverage-checklists.py` and `check-ac-references.py` on the spec.

- Run `scripts/check-deterministic-gates.py <plan> [<spec>]` or `--spec-only <spec>`. Checks report `SKIP` when the document they need is absent.

- Use the Mermaid fixer's assigned model.

Assign **judged checks** to `spec-reviewer` for specs or `plan-reviewer` for plans. Include test design, task breakdown and which criteria justify the work.

- These include the qualitative review, whether tests prove their criteria, "proofs are readable and sufficient", "how would this break?" and both optional checks.

- For plans, supply available interview brief paths alongside the public spec. Require independent [decision coverage](../../../formats/plan/references/plan-writing.md#testable-acceptance-criteria) before approval.

- Read [the optional checks](self-review-toggle-checks.md) only for enabled checks.
- Use `effort=high` for each reviewer. `xhigh` and `max` take longer without improving accuracy.

Finish automated checks and fixes before review.

## Qualitative pass

Assign both documents to the reviewer (`title=Qualitative review of spec and plan`). Only PR size blocks approval here.

**Skip and report this checklist when `qualitative_pass` is false** (SKILL.md toggles). Dispatch the always-on checks.

- **Placeholders**. Look for TBD, TODO, XXX or vague requirements.

- **Contradictions**. Check for conflicts within and between documents.

- **Scope**. Does the interview reveal work beyond one spec?
  - Identify independent parts for the caller to record as sub-projects.
  - Skip if the caller considered splitting before writing the spec.

- **PR size**. Does `plan-tasks-and-appendix.md` allow one reviewable PR or require several?
  - An oversized PR blocks approval unless the user waives it.

- **Ambiguity**. Clarify any requirement with multiple interpretations or leave a `**QUESTION:**` marker.

- **Completeness**. Do Testable Acceptance Criteria cover every spec Goal, Success Metric/KPI, User Story, Non-Functional/Technical Requirement, corner case and failure mode?

- **Blast radius**. Does the document list everything that reads or writes each field, table or contract the change adds, removes or moves?
  - Verify this independently with grep.
  - Criteria and tests can miss code that still reads a deleted field.

- **Human review.** Can a newcomer execute the plan using the repository and the main text?

## Mechanical defects - one repaired, one reported

Run both checks independently of reviewer judgment.

- **Artifacts Valid**. Run `scripts/check-mermaid-renders.py` on each resolved document path. Send failures to `agent(subAgent=mermaid-fixer, title=Fix spec/plan diagram)`.

- **Density**. Run `check-doc-format.py` on resolved documents for density, bullet spacing, structure and hard wraps.
  - Run after mermaid validation because diagram repairs add lines to measure.

  - Report violating files and lines in self-review output. Never file a `[Scout]`.

  - Authors fix density during edits. Report remaining issues once without queuing work.

**Both are always on. Repair only Mermaid failures.**

Broken diagrams are unreadable. Changing line breaks requires judgment and has split bullets.

## Every criterion has a test

Each plan UTAC and DTAC in `## Testable Acceptance Criteria` needs at least one test under `Automated tests` or a review check under `Proofs` (`plan-tasks-and-appendix.md`).

- Run `scripts/check-ac-coverage.py <plan> [<spec>]` to verify these entries. Exit 1 blocks approval.
  - With a spec, check every spec UTAC appears verbatim in the plan.

- Start the review only after the script passes.
  - Ask `agent(subAgent=plan-reviewer, title=Judge criterion-to-test coverage)` whether each listed test *proves* its criterion.

- List uncovered criteria and tests that fail to prove their criterion. Both block approval.

## Proofs are readable and sufficient

Dispatch the document's reviewer. Check for the exact collapsed scoring legend from the authoring template immediately after `## Testable Acceptance Criteria`, before any criterion.

Review each proof bullet independently with `bro` and `unslop`. Each must name one concrete artifact and what the reader should see in at most two short sentences.

Check that the method supports the planned score, the required score matches the catalog, and actual scores are absent.

Report every planned score below required. Never lower required scores to match the plan.

Return failed items to the editor and re-check them before approval.

## Every template section is written

Use `scripts/check-sections.py <doc> <template>` to list missing `## ` headings. Exit 1 blocks approval.

Extra sections and `N/A - <reason>` pass.

For plans, `## AS-IS`, `### Architecture` and `### General Flow` must open with a visible Mermaid diagram or contain only `N/A - <reason>`.

Start applicable `### Interfaces & Boundaries` sections with Mermaid. Follow the [plan format](../../../formats/plan/FORMAT.md) for limits and Technical Decisions.

For specs, `## Context Diagram` must open with a visible Mermaid diagram or contain only `N/A - <reason>`.

Check diagram content and exceptions in the [spec format](../../../formats/spec/FORMAT.md) or [plan format](../../../formats/plan/FORMAT.md).

The editor fixes diagram placement and omissions. The Mermaid fixer repairs render failures.

## Every test has a task

`scripts/check-test-distribution.py <plan>` checks that each test under Automated tests has a `// T<n>` tag that identifies a `### <n>.` task in the appendix's Task Breakdown.

Unmatched tests block approval.

Read tests through `/read-plan-tasks design-tests` only.

## How would this break?

Assign the documents to the reviewer (`title=Judge failure-mode coverage`).

With a spec, `scripts/check-coverage-checklists.py <spec>` verifies the appendix's `## Coverage Checklists` are complete. Exit 1 blocks approval.

For each criterion, ask "how would this break in production?" Flag any criterion with no identified failure mode. Withhold approval unless this check passes. No toggle disables it.

Check every omitted failure or corner case and every `None` group against the user's outcomes for specs or technical risks for plans.

Flag unsupported exclusions and gaps in the agreed inventory, including items marked `N/A` without a sound reason.

Without a spec, skip that script. Check the plan's DTACs.

## PR and Task dependency DAGs

Run `/read-plan-tasks validate-prs <plan>` and `/read-plan-tasks validate-tasks <plan>`. Exit 1 blocks approval.

The fresh reviewer blocks mismatches between `Dependencies` and [PR diagram](../../../formats/plan/FORMAT.md#pr-dependency-diagram) nodes, arrows, rounds or counts.
