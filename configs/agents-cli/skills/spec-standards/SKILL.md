---
name: spec-standards
description: "Supply the spec template and acceptance-criterion conventions for drafting or editing a feature specification."
user-invocable: false
instructions-budget: 1
---

# Spec standards

Use the feature brief as input and return the template and writing rules. The writer or editor makes changes to the spec in the checkout.

Follow [design-docs](../design-docs/SKILL.md) for where to keep the spec, which language and filename to use, and how to organize the appendix.

See [doc-standards](../doc-standards/SKILL.md) for page limits and [doc-sections-standards](../doc-sections-standards/SKILL.md) for glossary terms.

Use the [spec template](assets/spec-template.md). Keep the template instructions and this guidance out of the finished spec.

Follow [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md) for the shared format, EARS titles, scenarios, coverage inventories and proof entries.

Run `~/unix-utils/configs/agents-cli/scripts/get-authoring-template.py spec` to get the template path.

## Spec structure and appendix

Keep each section's limits in that section of the template so writers see them where they apply.

The literal `# Appendix` heading ends the part written for human readers. Everything below it is for AI use only.

Put each `<details>` block inside its Appendix section, below the `## ` heading. Keep each heading's exact text and level so a search for `## ` finds every section.

### Size limits

For everything above `# Appendix`, use `design-docs` as a flexible size guide.

Do not repeat details in the Appendix. For example, record each rejected alternative only in the Functional Decisions log.

Load `proof-standards` when writing the spec's verification or proof answer, and use its catalog as the guide.

Limit each AC's Given/When/Then body to 128 words, roughly the 70th percentile in existing specs.

A limit on the whole file can rule out large features and still miss a long criterion in a short spec. A limit per criterion works for both.

If a section exceeds its cap, rank the items by usefulness to the reader and keep the most useful ones regardless of writing order.

### Reading order and prose

Follow the template order. Start with the Executive Summary, Glossary, Background and Goals. Continue with the Context Diagram, User Stories and requirements. Finish with Testable Acceptance Criteria.

Apply the prose limit separately to Executive Summary, Background and Context, and Context Diagram.

Keep each section to four short paragraphs or fewer. Limit each paragraph to four sentences.

Exclude diagrams, tables, code blocks, lists and link definitions from the prose count. In the Executive Summary only, also exclude the `Prod check after deploy` line. Move extra detail to the appendix.

- Keep every paragraph to 5 lines or fewer. Use bullets for lists of three or more items and tables for items that share the same fields.

Readers who stop early get the overview. Those who continue have the context they need to understand the details.

### Sections that do not apply

Keep every heading. When a section does not apply, write `N/A - <reason>` in its body.

- For the Context Diagram, use this exception for a trivial change or one with no flow to show, such as a one-line configuration edit or a wording change.

- For User Stories, write just `N/A` when no distinct user role applies. No reason is needed.

## Guidance by section

### Glossary

- Place the Glossary immediately after the Executive Summary. Follow `doc-sections-standards` to simplify terms first, select up to eight essential terms and link to an optional Extended Glossary in the Appendix.
  - Readers new to the project need these terms to understand the diagrams and acceptance criteria.

### Background and context

Explain the business context, problem or opportunity that calls for the change. Keep this section within 512 words.

### Goals and success metrics

Describe the outcomes we want to achieve. Leave out implementation details.

### User stories

Write one story per bullet using `As a <role>, I want <capability> so that <benefit>.`

### Context and sequence diagrams

Follow `mermaid-diagrams`. Start with a C4 level 1 (C4L1) context diagram from the perspective of the users in the User Stories and Acceptance Criteria.

Add sequence diagrams when a flow needs them. Use compact, visible legends for custom markers.

Show both current behavior and the intended user-visible change when both matter. Use separate diagrams if combining them obscures the difference.

Let the diagram stand alone when it explains the system boundary. Add prose only for details it cannot show.

### Non-functional and technical requirements

Consider performance, security and module reuse. Include only the requirements that apply.

## User acceptance criteria

- [Instruction] State each acceptance criterion as observable behavior.
  - [Why] The implementer and reviewer can test the same requirement independently.

Write user criteria as `#### UTAC-n: title`. Use the spec template's scenario and proof blocks. Omit a separate "How success is verified" section.

### Coverage checklists

Start with the common edge cases and failure modes in `test-standards`. Trace the workflow for every foreseeable corner case and failure, including those specific to this domain. Define the expected outcome for each applicable case in the acceptance criteria.

Under Coverage Checklists in the Appendix, give each corner case a boundary row and each failure mode a failure-category row. Include both the shared categories and the additional cases you found.

Mark each row either `covered (<recap of the covering AC>)` or `N/A - <one-word reason>`.

Fail self-review if either checklist omits a row or leaves one unchecked.

For a trivial change such as a one-line config edit, or when a whole checklist does not apply, you may replace it with `**DECISION:** Skip <boundary|failure-category> checklist because <reason>`.

## Functional decisions in the appendix

Keep the log in chronological order in the Appendix. You may edit entries during refinement.

Once the user approves the plan and says to start work, insert the template's divider. Never edit anything above it.

Add revisions below the divider as new entries with `**Supersedes:**` references.

Give each decision its own collapsed `<details>` block with a one-line summary of the choice.

Use `__Chose__` for the approach and `__because__` for the reason. Under `__Discarded__`, name the alternative and explain why you rejected it.

Under `__Supersedes__`, quote the first ~60 characters of the entry you replaced.
