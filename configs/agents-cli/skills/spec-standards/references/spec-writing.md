# Writing acceptance criteria

Read this file once while filling in `assets/spec-template.md`. Keep guidance from this file and the template out of the finished spec.

For Testable Acceptance Criteria, also read `references/spec-acceptance-criteria.md`. The separate file keeps both references within their word budgets.

Keep each section's limits in that section of the template so writers see them where they apply.

## Body/appendix contract

The literal `# Appendix` heading ends the part written for human readers. Everything below it is for AI use only.

Put each `<details>` block inside its Appendix section, below the `## ` heading. Keep each heading's exact text and level so a search for `## ` finds every section.

## Size guideline

For everything above `# Appendix`, use [design-docs](../../design-docs/SKILL.md) as a flexible size guide.

Do not repeat details in the Appendix. For example, record each rejected alternative only in the Functional Decisions log.

Load `proof-standards` when writing the spec's verification or proof answer, and use its catalog as the guide.

Limit each AC's Given/When/Then body to 128 words, roughly the 70th percentile in existing specs.

A limit on the whole file can rule out large features and still miss a long criterion in a short spec. A limit per criterion works for both.

If a section exceeds its cap, rank the items by usefulness to the reader and keep the most useful ones regardless of writing order.

## Reading order and prose

Follow the template order. Start with the Executive Summary, Glossary, Background and Goals. Continue with the Context Diagram, User Stories and requirements. Finish with Testable Acceptance Criteria.

Apply the prose limit separately to Executive Summary, Background and Context, and Context Diagram.

Keep each section to four short paragraphs or fewer. Limit each paragraph to four sentences.

Exclude diagrams, tables, code blocks, lists and link definitions from the prose count. In the Executive Summary only, also exclude the `Prod check after deploy` line. Move extra detail to the appendix.

- Keep every paragraph to 5 lines or fewer. Use bullets for lists of three or more items and tables for items that share the same fields.

Readers who stop early get the overview. Those who continue have the context they need to understand the details.

## Background / Context

Explain the business context, problem or opportunity that calls for the change. Keep this section within 512 words.

## Goals and Success Metrics / KPIs

Describe the outcomes we want to achieve. Leave out implementation details.

## Glossary

- Place the Glossary immediately after the Executive Summary. Follow [doc-sections-standards](../../doc-sections-standards/SKILL.md) to simplify terms first, select up to eight essential terms and link to an optional Extended Glossary in the Appendix.
  - Readers new to the project need these terms to understand the diagrams and acceptance criteria.

## User Stories

Write one story per bullet using `As a <role>, I want <capability> so that <benefit>.`

## Non-Functional and Technical Requirements

Consider performance, security and module reuse. Include only the requirements that apply.

## N/A escapes

Keep every heading. When a section does not apply, write `N/A - <reason>` in its body.

- For the Context Diagram, use this exception for a trivial change or one with no flow to show, such as a one-line configuration edit or a wording change.

- For User Stories, write just `N/A` when no distinct user role applies. No reason is needed.

Follow `mermaid-diagrams`. Start with a C4 level 1 (C4L1) context diagram from the perspective of the users in the User Stories and Acceptance Criteria.
Add sequence diagrams when a flow needs them. Use compact, visible legends for custom markers.

Show both current behavior and the intended user-visible change when both matter. Use separate diagrams if combining them obscures the difference.

Let the diagram stand alone when it explains the system boundary. Add prose only for details it cannot show.

## Functional Decisions log

Keep the log in chronological order in the Appendix. You may edit entries during refinement.

Once the user approves the plan and says to start work, insert the template's divider. Never edit anything above it.

Add revisions below the divider as new entries with `**Supersedes:**` references.

Give each decision its own collapsed `<details>` block with a one-line summary of the choice.

Use `__Chose__` for the approach and `__because__` for the reason. Under `__Discarded__`, name the alternative and explain why you rejected it.

Under `__Supersedes__`, quote the first ~60 characters of the entry you replaced.
