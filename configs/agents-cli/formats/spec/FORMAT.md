# Spec format

The [problem brief](../interview-brief.md#problem-brief) supplies the goals, constraints and user-visible outcomes for the spec.

The English file `spec_<slug>.md` contains the main text and an appendix. Keep the [local interview record](../document-sources.md#local-interview-record) last.

See [glossary guidance](#glossary) and [size limits](#size-limits).

Use the [spec template](assets/spec-template.md). Keep the template instructions and this guidance out of the finished spec.

Follow [testable acceptance criteria](../tac.md) for EARS titles, scenarios, coverage inventories and [proof entries](../tac.md#proofs).

Use the [milestone split format](../milestone-split.md) when a spec exceeds a cap.

## Spec structure and appendix

The template lists each section's limits beside its heading.

The literal `# Appendix` heading separates the overview from supporting details. Follow [sources in specs and plans](../document-sources.md) so readers can check the evidence with just this document.

Put each `<details>` block inside its Appendix section, below the `## ` heading. Keep each heading's exact text and level so a search for `## ` finds every section.

### Size limits

Do not repeat details in the Appendix. For example, record each rejected alternative only in the Functional Decisions log.

Limit each AC's Given/When/Then body to 128 words, roughly the 70th percentile in existing specs.

### Reading order and prose

Follow the template order. Start with the Executive Summary, Glossary, Background and Goals. Continue with the Context Diagram, User Stories and requirements. Finish with Testable Acceptance Criteria.

Record `Prod check after deploy: yes|no` once in the opening metadata.

Apply the prose limit separately to Executive Summary, Background and Context, and Context Diagram.

Keep each section to four [small paragraphs](../small-paragraph.md) or fewer.

Exclude diagrams, tables, code blocks, lists and link definitions from the prose count. Move extra detail to the appendix.

- Keep every paragraph to 5 lines or fewer. Use bullets for lists of three or more items and tables for items that share the same fields.

Readers who stop early get the overview. Those who continue have the context they need to understand the details.

### Sections that do not apply

Keep every heading. When a section does not apply, write `N/A - <reason>` in its body.

- For the Context Diagram, use this exception for a trivial change or one with no flow to show, such as a one-line configuration edit or a wording change.

- For User Stories, write just `N/A` when no distinct user role applies. No reason is needed.

## Guidance by section

### Glossary

- Put the Glossary after the Executive Summary. Define up to eight essential terms in plain language. Link to an Extended Glossary in the Appendix if needed.
  - Readers new to the project need these terms to understand the diagrams and acceptance criteria.

### Background and context

Explain the business context, problem or opportunity that calls for the change. Keep this section within 512 words.

### Goals and success metrics

Describe the outcomes we want to achieve. Leave out implementation details.

### User stories

Write one story per bullet using `As a <role>, I want <capability> so that <benefit>.`

### Context and sequence diagrams

Start with a Mermaid C4 level 1 (C4L1) context diagram from the perspective of the users in the User Stories and Acceptance Criteria.

Add sequence diagrams when a flow needs them. Use compact, visible legends for custom markers.

Show both current behavior and the intended user-visible change when both matter. Use separate diagrams if combining them obscures the difference.

Let the diagram stand alone when it explains the system boundary. Add prose only for details it cannot show.

### Non-functional and technical requirements

Consider performance, security and module reuse. Include only the requirements that apply.

## User acceptance criteria

State each acceptance criterion as observable behavior.

The implementer and reviewer can test the same requirement independently.

Write user criteria as `#### UTAC-n: title`. Use the spec template's scenario and proof blocks. Omit a separate "How success is verified" section.

### Coverage checklists

Include every foreseeable corner case and failure, including those specific to this domain.

Define the expected outcome for each applicable case in the acceptance criteria.

Under Coverage Checklists in the Appendix, give each corner case a boundary row and each failure mode a failure-category row. Include both the shared categories and the additional cases you found.

Mark each row either `covered (<recap of the covering AC>)` or `N/A - <one-word reason>`.

Each checklist must contain all applicable rows, with none left unchecked.

For a trivial change such as a one-line config edit, or when a whole checklist does not apply, you may replace it with `**DECISION:** Skip <boundary|failure-category> checklist because <reason>`.

## Functional decisions in the appendix

The spec appendix contains the [decision log](../decision-log.md) under `## Functional Decisions`.
