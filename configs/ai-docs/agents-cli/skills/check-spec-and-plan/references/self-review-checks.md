# Self-review checks

Read before human review. Specs are optional.

## Who checks what

**Deterministic checks** run in scripts or renderers.

- Members: `scripts/check-mermaid-renders.py`, the density checks, `check-hard-wrap.py`, `scripts/check-sections.py`, `scripts/check-test-distribution.py`.
  - `/read-plan-tasks validate-prs`, `/read-plan-tasks validate-tasks`, `/read-plan-tasks validate-projection`, `scripts/check-files-union.py`, `check-ac-task-consistency.py`, `check-ac-references.py`.
  - With a spec: `check-ac-coverage.py`, `check-coverage-checklists.py`, `check-ac-references.py` on the spec.

- Run `scripts/check-deterministic-gates.py <plan> [<spec>]` or `--spec-only <spec>`. Gates without their document report `SKIP`.

- Let the Mermaid fixer use its pinned model. `check-subagent-dispatch-policy.py` rejects overrides.

**Judged checks** go to the blocked document's reviewer. Use `spec-reviewer` for specs and `plan-reviewer` for plans. The latter judges test design, task decomposition, and criterion tracing.

- Members: the qualitative pass, the semantic half of "every criterion has a test", "proofs are readable and sufficient", "how would this break?", and the two toggled checks.
- Toggled checks: read `references/self-review-toggle-checks.md` only when that toggle is on.
- Dispatch each at `effort=high`, matching its pin - `xhigh` and `max` buy latency, not accuracy.

Finish the deterministic recovery loop in SKILL.md before dispatching judges so they receive documents that pass the scripts.

## Qualitative pass

Dispatch the routed judge (`title=Qualitative review of spec and plan`) over both docs; only the PR-size item blocks.

**Skip this checklist when `qualitative_pass` is false** (SKILL.md's toggles) - state it was skipped; the dispatch still runs with this file's always-on checks.

- **Placeholders**: any TBD, TODO, XXX or vague requirements lingering?
- **Contradictions**: do sections within one doc disagree, or does the plan contradict the spec?
- **Scope**: is this still single-spec-sized, or did the interview reveal hidden decomposition?
  - If decomposable, hand it back to the caller, who owns how sub-projects are recorded.
  - A caller that probed decomposition before the spec was written skips this item.

- **PR size**: does the work fit one reviewable PR, or stage into several per `plan-tasks-and-appendix.md`'s splitting rules?
  - An oversized PR blocks approval unless the user waives it.

- **Ambiguity**: could any requirement be read two ways? Pick one and make it explicit, or leave a `**QUESTION:**` marker.
- **Completeness**: does the Testable Acceptance Criteria section cover every Goal, Success Metric/KPI, User Story and Non-Functional/Technical Requirement in the spec - plus every corner case and failure mode?

- **Blast radius**: for every field, table or contract the change adds, drops, or moves, does the doc list every reader and writer?
  - Find them by grep in the repo, never from the doc's own claim.
  - Why: a reader the doc misses keeps reading a field that is gone, and no criterion or test ever points at it.

- **Human-Reviewable**: judge the body above `# Appendix`, against the 1-6 page guideline - could a novice succeed with just this plan and repo?

## Mechanical defects - one repaired, one reported

Both measure rather than judge - never inline.

- **Artifacts Valid**: `scripts/check-mermaid-renders.py` on each resolved doc path; a failure routes to `agent(subAgent=mermaid-fixer, title=Fix spec/plan diagram)`.

- **Density**: use `check-doc-format.py` for density, bullet gaps and structure, and hard wraps on the resolved docs.
  - Runs after mermaid validation: repairing a diagram adds lines density must measure.

  - On any violation, name the file and the off-standard lines in the self-review output - never file a `[Scout]` for it.

  - Why: the writer and editor agents fix density as they write, so a residue is reported once, never queued as later work.

**No toggle switches either off, but only the mermaid failure repairs itself.**

Why: an unrenderable diagram is broken outright; reflowing prose is a judgment call that has split bullets.

## Every criterion has a test

Every UTAC and DTAC entry in the plan's `## Testable Acceptance Criteria` is proven by ≥1 leaf in its `Automated tests` details block, or by a review check in its `Proofs` details block (mechanics: `plan-tasks-and-appendix.md`).

- Mechanical half - `scripts/check-ac-coverage.py <plan> [<spec>]` checks that every entry has a test leaf or a review check; exit 1 blocks.
  - With a spec, it also checks every spec UTAC is copied into the plan verbatim.

- Semantic half - runs after the mechanical half passes, never in parallel.
  - Dispatch `agent(subAgent=plan-reviewer, title=Judge criterion-to-test coverage)` to judge whether each test leaf *proves* its criterion.

- Output: uncovered criteria + test leaves that do not prove their criterion (empty = pass); block approval if non-empty.

## Proofs are readable and sufficient

Dispatch the document's reviewer. Check for the exact collapsed scoring legend from the authoring template immediately after `## Testable Acceptance Criteria`, before any criterion.

Review each proof bullet independently with `bro` and `unslop`. It must name one concrete artifact and what the reader should see in at most two short sentences. Check that the method supports the planned score, the required score matches the catalog, and no actual score appears in the document. Report every shortfall where planned is below required. Never lower the required score to match the plan.

Return failed items to the editor and re-check them before approval.

## Every template section is written

Use `scripts/check-sections.py <doc> <template>` instead of a visual check. It lists missing `## ` headings and blocks approval with exit 1.

The runner calls `get-authoring-template.py` for each canonical template. Extra sections and `N/A - <reason>` bodies pass.

For plans, `## AS-IS`, `### Architecture` and `### General Flow` open with visible Mermaid or contain only `N/A - <reason>`. Diagram optional for `### Interfaces & Boundaries`. Follow plan-standards' limits and Technical Decisions rules.

For specs, `## Context Diagram` must open with a visible Mermaid diagram or contain only `N/A - <reason>`.

Use the applicable spec-standards or plan-standards for diagram content and when the exception applies.

The spec or plan editor fixes diagram placement and omissions in its document. `check-mermaid-renders.py` verifies rendering. The mermaid fixer repairs render failures.

## Every test has a task

`scripts/check-test-distribution.py <plan>` asserts every leaf of the criteria's Automated tests trees carries a `// T<n>` tag naming a `### <n>.` task of the appendix Task Breakdown.

Output: each leaf whose tag names no task; empty = pass, block otherwise.

It reads the leaves through `/read-plan-tasks design-tests`, never by hand.

## How would this break?

Dispatch the routed judge (`title=Judge failure-mode coverage`) on the docs - never sweep inline; a listed failure mode's realness is a blind spot its author can't see.

With a spec, `scripts/check-coverage-checklists.py <spec>` settles whether the spec appendix's `## Coverage Checklists` are instantiated; exit 1 blocks.

Then ask, for every criterion, "how would this break in production?" - flag any with no surfaced failure mode. Fail-closed; no toggle removes it.

With no spec, skip that script; the plan's own UTAC and DTAC entries are the criterion set.

## PR and Task dependency DAGs

- `/read-plan-tasks validate-prs <plan>` validates the PR Breakdown's `Depends on:` graph (trivial on `Single PR.`); exit 1 blocks.
- `/read-plan-tasks validate-tasks <plan>` runs the same on the Task Breakdown's graph; exit 1 blocks.
