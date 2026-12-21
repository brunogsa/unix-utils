# Writing acceptance criteria

Read this file once while filling in `assets/spec-template.md`. Keep guidance from this file and the template out of the finished spec.

For Testable Acceptance Criteria, also read `references/spec-acceptance-criteria.md`. The separate file keeps both references within their word budgets.

Keep section limits in the template at the sections they govern so the source of each limit stays alongside its content.

## Body/appendix contract

The literal `# Appendix` heading ends the part written for human readers. Everything below it is for AI use only.

Put each `<details>` block inside its Appendix section, below the `## ` heading. Keep each heading's exact text and level so a search for `## ` finds every section.

## Size guideline

For the human body (everything above `# Appendix`), use [design-docs](../../design-docs/SKILL.md) as a soft guideline.

Do not repeat details in the Appendix. For example, record each rejected alternative only in the Functional Decisions log.

Load `proof-standards` when writing the spec's verification or proof answer, and use its catalog as the guide.

Limit each AC's Given/When/Then body to 128 words, roughly the 70th percentile in existing specs.

A file-wide cap can exclude large features while missing a long AC in a short spec. A per-AC limit works at either size.

If a section exceeds its cap, rank the items by usefulness to the reader and keep the most useful ones regardless of writing order.

## Reading order and prose

Follow the template order. Start with the Executive Summary, Glossary, Background and Goals. Continue with the Context Diagram, User Stories and requirements. Finish with Testable Acceptance Criteria.
Apply the explanatory section limits in `doc-sections-standards` throughout.

- Keep every paragraph to 5 lines or fewer. Write a list of three or more items as bullets, and same-shape items as a table.

Readers who stop early get the overview. Those who continue have the context they need to understand the details.

## Background / Context

Explain the business context, problem or opportunity that calls for the change. Follow the explanatory section limits in `doc-sections-standards` and the 512-word cap.

## Goals and Success Metrics / KPIs

Describe the outcomes we want to achieve. Leave out implementation details.

## Glossary

- Place the Glossary immediately after the Executive Summary. Follow [doc-sections-standards](../../doc-sections-standards/SKILL.md) to simplify terms first, select up to eight essential terms and link to an optional Extended Glossary in the Appendix.
  - Why: a reader unfamiliar with the project needs the terms to understand diagrams and acceptance criteria.

## User Stories

Write one story per bullet using `As a <role>, I want <capability> so that <benefit>.`

## Non-Functional and Technical Requirements

Consider performance, security and module reuse. Include only the requirements that apply.

## N/A escapes

Keep every heading. When a section does not apply, write `N/A - <reason>` in its body.

- Context Diagram: for a trivial or no-flow change (one-line config, copy tweak).
- User Stories: when no distinct user role applies, bare `N/A` with no reason clause needed.

Follow `mermaid-diagrams` and lead with a C4L1 context diagram from the perspective of the users in the User Stories and Acceptance Criteria.
Add sequence diagrams when a flow needs them. Use compact, visible legends for custom markers.

Show both current behavior and the intended user-visible change when both matter. Use separate diagrams if combining them obscures the difference.
A validated diagram helps reviewers see the system boundary. Reserve prose for what the diagram cannot show and follow the shared explanatory section limits.

## Functional Decisions log

Keep the log in chronological order in the Appendix. You may edit entries during refinement.

Once the user approves the plan and signals execution start, insert the template's divider and freeze everything above it.
Append revisions below the divider as new entries with `**Supersedes:**` references.

Give each decision its own collapsed `<details>` block with a one-line summary of the choice.

`__Chose__`: approach. `__because__`: reason. `__Discarded__`: alternative plus why it lost. `__Supersedes__`: first ~60 chars of prior entry replaced.
