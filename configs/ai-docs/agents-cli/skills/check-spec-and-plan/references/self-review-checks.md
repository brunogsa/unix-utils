# Self-review checks

Read before human review. Specs are optional.

## Who checks what

**Deterministic checks** run in scripts or renderers.

- Members: `scripts/check-mermaid-renders.py`, the density checks, `check-hard-wrap.py`, `scripts/check-sections.py`, `scripts/check-test-distribution.py`.
  - `scripts/check-ac-item-coverage.py` validates the shared criterion groups and inventory coverage in each supplied spec and plan. An invalid group or coverage reference blocks approval.
  - `/read-plan-tasks validate-prs`, `/read-plan-tasks validate-tasks`, `/read-plan-tasks validate-projection`, `scripts/check-files-union.py`, `check-ac-task-consistency.py`, `check-ac-references.py`.
  - With a spec: `check-ac-coverage.py`, `check-coverage-checklists.py`, `check-ac-references.py` on the spec.

- Run `scripts/check-deterministic-gates.py <plan> [<spec>]` or `--spec-only <spec>`. Gates without their document report `SKIP`.

- Let the Mermaid fixer use its pinned model. `check-subagent-dispatch-policy.py` rejects overrides.

**Judged checks** go to the blocked document's reviewer: `spec-reviewer` for specs, `plan-reviewer` for plans (including test design, task decomposition and criterion tracing).

- Members: the qualitative pass, the semantic half of "every criterion has a test", "proofs are readable and sufficient", "how would this break?", and the two toggled checks.

- Toggled checks: read `references/self-review-toggle-checks.md` only when that toggle is on.
- Dispatch each at pinned `effort=high`. `xhigh` and `max` increase latency without improving accuracy.

Finish SKILL.md's deterministic recovery loop before judges receive the passing docs.

## Qualitative pass

Dispatch the routed judge (`title=Qualitative review of spec and plan`) over both docs; only the PR-size item blocks.

**Skip and report this checklist when `qualitative_pass` is false** (SKILL.md toggles). Dispatch the always-on checks.

- **Placeholders**: any TBD, TODO, XXX or vague requirements?

- **Contradictions**: within either doc or between them?

- **Scope**: does the interview reveal work beyond a single spec?
  - Return decomposable work to the caller, who owns sub-project recording.
  - Skip if the caller probed decomposition before writing the spec.

- **PR size**: one reviewable PR or several per `plan-tasks-and-appendix.md`'s splitting rules?
  - An oversized PR blocks approval unless the user waives it.

- **Ambiguity**: clarify any requirement with multiple interpretations or leave a `**QUESTION:**` marker.

- **Completeness**: do Testable Acceptance Criteria cover every spec Goal, Success Metric/KPI, User Story, Non-Functional/Technical Requirement, corner case and failure mode?

- **Blast radius**: does the doc list every reader and writer of added, dropped or moved fields, tables and contracts?
  - Find them by grepping the repo independently of the doc's claims.
  - Why: omitted readers can keep reading deleted fields without any criterion or test detecting them.

- **Human-Reviewable**: can a novice succeed with the plan body above `# Appendix` (1-6 pages) and the repo alone?

## Mechanical defects - one repaired, one reported

Run both measurements outside the reviewer's inline judgment.

- **Artifacts Valid**: `scripts/check-mermaid-renders.py` on each resolved doc path; a failure routes to `agent(subAgent=mermaid-fixer, title=Fix spec/plan diagram)`.

- **Density**: use `check-doc-format.py` for density, bullet gaps and structure, and hard wraps on the resolved docs.
  - Run after mermaid validation because diagram repairs add lines to measure.

  - Report violating files and lines in self-review output. Never file a `[Scout]`.

  - Why: writers and editors fix density during editing, so report residue once without queuing work.

**Both are always on. Repair only Mermaid failures.**

Why: an unrenderable diagram is broken outright; reflowing prose is a judgment call that has split bullets.

## Every criterion has a test

Every plan UTAC and DTAC in `## Testable Acceptance Criteria` needs ≥1 `Automated tests` details leaf or a `Proofs` details review check (`plan-tasks-and-appendix.md`).

- Mechanical half: `scripts/check-ac-coverage.py <plan> [<spec>]` checks each entry's test leaf or review check. Exit 1 blocks.
  - With a spec, check every spec UTAC appears verbatim in the plan.

- Semantic half runs only after the mechanical half passes.
  - Dispatch `agent(subAgent=plan-reviewer, title=Judge criterion-to-test coverage)` to judge whether each test leaf *proves* its criterion.

- Output: uncovered criteria + test leaves that do not prove their criterion (empty = pass); block approval if non-empty.

## Proofs are readable and sufficient

Dispatch the document's reviewer. Check for the exact collapsed scoring legend from the authoring template immediately after `## Testable Acceptance Criteria`, before any criterion.

Review each proof bullet independently with `bro` and `unslop`. Each must name one concrete artifact and what the reader should see in at most two short sentences.

Check that the method supports the planned score, the required score matches the catalog, and the document omits actual scores.

Report every planned score below required. Never lower required scores to match the plan.

Return failed items to the editor and re-check them before approval.

## Every template section is written

Use `scripts/check-sections.py <doc> <template>` to list missing `## ` headings. Exit 1 blocks approval.

The runner calls `get-authoring-template.py` for each canonical template. Extra sections and `N/A - <reason>` bodies pass.

For plans, `## AS-IS`, `### Architecture` and `### General Flow` open with visible Mermaid or contain only `N/A - <reason>`. Diagram optional for `### Interfaces & Boundaries`. Follow plan-standards' limits and Technical Decisions rules.

For specs, `## Context Diagram` must open with a visible Mermaid diagram or contain only `N/A - <reason>`.

Use the applicable spec-standards or plan-standards for diagram content and when the exception applies.

The document's editor fixes diagram placement and omissions. `check-mermaid-renders.py` verifies rendering. The Mermaid fixer repairs render failures.

## Every test has a task

`scripts/check-test-distribution.py <plan>` asserts every leaf of the criteria's Automated tests trees carries a `// T<n>` tag naming a `### <n>.` task of the appendix Task Breakdown.

Output: each leaf whose tag names no task; empty = pass, block otherwise.

It reads the leaves through `/read-plan-tasks design-tests`, never by hand.

## How would this break?

Dispatch the routed judge (`title=Judge failure-mode coverage`) on the docs. Never sweep inline because authors can miss unrealistic failure modes.

With a spec, `scripts/check-coverage-checklists.py <spec>` checks that its appendix's `## Coverage Checklists` are instantiated. Exit 1 blocks.

Then ask, for every criterion, "how would this break in production?" - flag any with no surfaced failure mode. Fail-closed; no toggle removes it.

Challenge every omitted failure or corner case and every `None` group against the user's outcomes (spec) or technical risks (plan). Flag unsupported exclusions and gaps in the agreed inventory, including items marked `N/A` without a sound reason.

With no spec, skip that script; the plan's own UTAC and DTAC entries are the criterion set.

## PR and Task dependency DAGs

- `/read-plan-tasks validate-prs <plan>` validates the PR Breakdown's `Depends on:` graph (trivial on `Single PR.`); exit 1 blocks.
- `/read-plan-tasks validate-tasks <plan>` runs the same on the Task Breakdown's graph; exit 1 blocks.
