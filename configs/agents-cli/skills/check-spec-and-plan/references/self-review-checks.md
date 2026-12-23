# Self-review checks

Read before human review. A spec is optional.

## Who checks what

Run [the offline link check](../scripts/check-document-links.py) on each document through the gate runner. It checks destination syntax only.

Before comparing documents, have the fresh reviewer read each in isolation and apply [the source rules](../../../formats/document-sources.md). Verify internal anchors, published lines and public URLs. Reject dependencies on a checkout, scratchpad or companion file even in plain prose.

**Deterministic checks** run in scripts or renderers.

- These include `scripts/check-mermaid-renders.py`, the density checks, `check-hard-wrap.py`, `scripts/check-sections.py`, `scripts/check-test-distribution.py`.
  - `scripts/check-ac-item-coverage.py` checks criterion groups and inventory coverage in each document. Invalid groups or coverage references block approval.
  - `/read-plan-tasks validate-prs`, `/read-plan-tasks validate-tasks`, `/read-plan-tasks validate-projection`, `scripts/check-files-union.py`, `check-ac-task-consistency.py`, `check-ac-references.py`.
  - With a spec, include `check-ac-coverage.py`, `check-coverage-checklists.py` and `check-ac-references.py` on the spec.

- Run `scripts/check-deterministic-gates.py <plan> [<spec>]` or `--spec-only <spec>`. Checks report `SKIP` when the document they need is absent.

- Let the Mermaid fixer use its assigned model. `check-subagent-dispatch-policy.py` rejects overrides.

Assign **judged checks** to `spec-reviewer` for specs or `plan-reviewer` for plans. Include test design, task breakdown and which criteria justify the work.

- These include the qualitative review, whether tests prove their criteria, "proofs are readable and sufficient", "how would this break?" and both optional checks.

- Read [the optional checks](self-review-toggle-checks.md) only for enabled checks.
- Use `effort=high` for each reviewer. `xhigh` and `max` take longer without improving accuracy.

Finish SKILL.md's automated checks and fixes before starting reviewers.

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

- **Human review.** Can a newcomer do the work using only the repository and the plan above `# Appendix`? Does that core fit the [page limits](../../doc-standards/SKILL.md)?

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

The runner calls `get-authoring-template.py` for each official template. Extra sections and `N/A - <reason>` bodies pass.

For plans, `## AS-IS`, `### Architecture` and `### General Flow` must open with a visible Mermaid diagram or contain only `N/A - <reason>`.

Diagrams are optional for `### Interfaces & Boundaries`. Follow the [plan format](../../../formats/plan/FORMAT.md) for limits and Technical Decisions.

For specs, `## Context Diagram` must open with a visible Mermaid diagram or contain only `N/A - <reason>`.

Check diagram content and exceptions in the [spec format](../../../formats/spec/FORMAT.md) or [plan format](../../../formats/plan/FORMAT.md).

The editor fixes diagram placement and omissions. `check-mermaid-renders.py` verifies rendering. The Mermaid fixer repairs render failures.

## Every test has a task

`scripts/check-test-distribution.py <plan>` checks that each test under Automated tests has a `// T<n>` tag that identifies a `### <n>.` task in the appendix's Task Breakdown.

List tests without matching tasks. Any entry blocks approval.

Read test entries only through `/read-plan-tasks design-tests`.

## How would this break?

Assign the documents to the reviewer (`title=Judge failure-mode coverage`). Never review them yourself. Authors can overlook unrealistic failure scenarios.

With a spec, `scripts/check-coverage-checklists.py <spec>` verifies the appendix's `## Coverage Checklists` are complete. Exit 1 blocks approval.

For each criterion, ask "how would this break in production?" Flag any criterion with no identified failure mode. Withhold approval unless this check passes. No toggle disables it.

Check every omitted failure or corner case and every `None` group against the user's outcomes for specs or technical risks for plans.

Flag unsupported exclusions and gaps in the agreed inventory, including items marked `N/A` without a sound reason.

Without a spec, skip that script. Check the plan's UTACs and DTACs.

## PR and Task dependency DAGs

Run `/read-plan-tasks validate-prs <plan>` and `/read-plan-tasks validate-tasks <plan>`. Exit 1 blocks approval.

The fresh reviewer blocks mismatches between `Depends on` and [PR diagram](../../../formats/plan/FORMAT.md#pr-dependency-diagram) nodes, arrows, rounds or counts.
