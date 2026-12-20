# Writing acceptance criteria

Read once by the authoring agent while filling in `assets/spec-template.md`. Rules only - the skeleton carries none, so they live here.

Never copy guidance text from this or the template into the written doc - the doc holds content only.

Read `references/spec-acceptance-criteria.md` alongside this file for the Testable Acceptance Criteria section - split out to keep each file under its word budget.

Keep section limits in the template at the sections they govern so the source of each limit stays alongside its content.

## Body/appendix contract

The human body is everything above the literal `# Appendix` heading. It ends there, and every section below is AI-only.

Appendix `## ` headings come heading-first, with a `<details>` collapsible inside - never wrapping an entire heading. Every heading keeps its exact text and level, so grepping `## ` still finds each section.

## Size guideline

For the human body (everything above `# Appendix`), use [design-docs](../../design-docs/SKILL.md) as a soft guideline.

When a detail the AI needs is already carried by another section, the Appendix does not repeat it - a rejected alternative lives once, in the Functional Decisions log.

Load `proof-standards` when writing the spec's verification or proof answer, and use its catalog as the guide.

Keep each AC's Given/When/Then body to ≤128 words - roughly the 70th percentile of what specs already write, so this tightens existing practice instead of inventing new discipline.

A flat file-wide cap punishes a large spec or sits meaningless on a small one; a per-AC cap scales with the feature and still catches one bloated AC in an otherwise-compliant file.

When a section is over its cap, rank its items by usefulness to the reader, most useful first, and keep the top ones - never trim by the order they were written.

## Reading order and prose

Follow the template's reading order: Executive Summary, Glossary, scope (Background, Goals), Context Diagram, behavior (User Stories, requirements), then Testable Acceptance Criteria. Apply the explanatory section limits in `doc-sections-standards` throughout.

- Keep every paragraph to 5 lines or fewer. Write a list of three or more items as bullets, and same-shape items as a table.

Why: a reader who stops early still leaves with the high-level picture, and detail only arrives once its frame is known.

## Background / Context

Why this change is needed - business context, pain point, or opportunity. Follow the explanatory section limits in `doc-sections-standards` and the 512-word cap.

## Goals and Success Metrics / KPIs

What we want to achieve (outcomes, not implementation).

## Glossary

- Write the Glossary immediately after the Executive Summary. Use [doc-sections-standards](../../doc-sections-standards/SKILL.md) to simplify terms first, select up to eight essential terms and link to an optional Extended Glossary in the Appendix.
  - Why: a reader unfamiliar with the project needs the terms to understand diagrams and acceptance criteria.

## User Stories

Pattern: `As a <role>, I want <capability> so that <benefit>.` - one per bullet.

## Non-Functional and Technical Requirements

Prompt: performance, security, module reuse. Instantiate what applies, skip the rest.

## N/A escapes

Every section keeps its heading even when it doesn't apply - write `N/A - <reason>` as the body instead of deleting the section:

- Context Diagram: for a trivial or no-flow change (one-line config, copy tweak).
- User Stories: when no distinct user role applies, bare `N/A` with no reason clause needed.

Follow the `mermaid-diagrams` skill for the Context Diagram's conventions - lead with a C4L1 context diagram (plus sequence diagrams when a flow needs them), from the perspective of the users in the User Stories and Acceptance Criteria. A validated picture is the fastest way for the reviewer to grasp the system boundary; add prose only for what it can't show. Show the current behavior and intended user-visible change when both matter. Use separate diagrams if combining them obscures the difference. Follow the shared explanatory section limits and use compact visible legends for custom markers.

## Functional Decisions log

Lives in the Appendix. Chronological log, editable during refinement.

Once the user approves the plan and signals execution start, insert the divider line already present in the template and switch to append-only - revisions become new entries with `**Supersedes:**` references rather than in-place edits.

Entries above the divider stay editable until execution starts; afterwards, append below it only.

Each decision is its own collapsed `<details>`, with the summary carrying a one-line gist of the choice.

`__Chose__`: approach. `__because__`: reason. `__Discarded__`: alternative plus why it lost. `__Supersedes__`: first ~60 chars of prior entry replaced.
