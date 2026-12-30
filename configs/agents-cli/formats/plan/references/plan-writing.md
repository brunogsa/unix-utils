# Writing the implementation plan

Keep every [template](../assets/plan-template.md) heading. Remove template instructions.

Use the [task and PR guide](plan-tasks-and-appendix.md) for criterion tests, both breakdowns and decision logs.

## Body/appendix contract

End the body at literal `# Appendix`. Keep exact appendix `## ` headings outside `<details>` so scripts can match them.

Put task headings directly under Task Breakdown.

## Size guideline

Limit each appendix task to 256 words across all fields, including proof and files.

## Spec line

Give the spec title on `Spec:` and include necessary context. Otherwise write `Spec: N/A - plan-only run`.

After `Spec:`, exported plans include ``Issues: <tracker> `<container URL>` `` with a backticked URL. Use `linear`, `jira` or `github`.

For plans predating 2026-12-19, accept ``Linear: `<URL>` `` as tracker `linear` until 2027-03-19. Reject that legacy format after the cutoff.

## N/A escapes

Keep each heading. When a section does not apply, write only `N/A - <reason>` beneath it.

- AS-IS when no existing system changes.

- Architecture for trivial changes.

- Interfaces & Boundaries when no relevant interface or boundary changes.

- General Flow for trivial changes or changes without a flow.

- Threat Model when no trust boundary is crossed.

For one task or independent tasks, replace the Task Breakdown dependency DAG with `N/A - no task dependencies`.

Write a complete entry even for one PR.

For multiple PRs, including independent ones, follow the [PR dependency diagram rules](../FORMAT.md#pr-dependency-diagram).

## Reading order and prose

Present facts before design choices so readers can check the proposed solution against constraints.

- **AS-IS** states facts only. Describe existing systems, constraints and contracts.

  Support each fact with a [verified source or appendix entry](../../document-sources.md).

- **TO-BE** presents **Architecture**, **Interfaces & Boundaries**, then **General Flow**.

- Connect sections by citing earlier facts without repeating them.

- Use plain language. Define jargon in the Glossary.

- Keep exhaustive detail in appendix tasks.

- Limit paragraphs to five lines. Use bullets for three or more items and tables for uniform records.

## Testable acceptance criteria

Record `Prod check after deploy: yes|no` once in opening metadata. Omit standalone Test Design, Verification and Verification per TAC sections.

Follow the [TAC format](../../tac.md). Preserve spec UTAC IDs, groups, inventory IDs, coverage, verbatim titles and scenarios. Give DTACs separate inventories.

Before tasks, derive DTACs from every approved decision. Name affected skills, artifacts or behaviors, changes, preserved behavior and verification. Group only identical observable outcomes with identical verification.

Classify each decision as adopted, modified, removed, declined, deferred or already covered. Explain exclusions. Trace decisions, criteria, tasks and PRs both ways. Include [sources and context](../../document-sources.md).

Record agreed checks per criterion. Put executable cases in `Automated tests`. When review is the only check, explain why in `Automated tests` and describe the check in `Proofs`.

## Glossary

After the Executive Summary, define up to eight terms plainly so newcomers can read the diagrams, decisions and criteria. Link any Extended Glossary in the Appendix.

## Explanatory sections

Limit Executive Summary, AS-IS, Architecture, Interfaces & Boundaries and General Flow to four [small paragraphs](../../small-paragraph.md) each.

Exclude diagrams, tables, code blocks, lists and link definitions from this paragraph count. Move supporting details to the appendix.

Split oversized documents into smaller spec and plan pairs when source limits fail.

## Diagram conventions

Start each applicable section with one main Mermaid diagram. Include a visible legend for custom markers.

- **AS-IS** maps affected systems, current interfaces and dependencies.

- **Architecture** shows proposed components and relationships in a simple flowchart or C4 level 1 (C4L1) diagram.

- **Interfaces & Boundaries** shows contracts, types, state owners and trust boundaries.

- **General Flow** uses a sequence diagram or flowchart. Show entry, data movement, module order and branches without code.

Explain only missing context outside diagrams, including evidence, exceptions, limits and consequences. Link consequential choices to Technical Decisions.

Limit each of the four design sections to 256 rendered words. Count everything, including nested lists, tables and code blocks.

Count Mermaid content in AS-IS. Exclude it only in TO-BE.

Move excess implementation details to the relevant appendix tasks.

Omit recaps and numbered walkthroughs. Use diagrams alone when they tell newcomers everything needed.

## Design comparison

For each consequential choice, compare at least two viable options actually considered, including the selected one, in the collapsed Technical Decisions appendix. Explain single feasible options.

Show module boundaries, types, interface signatures, state owners and where raw input becomes trusted domain data.

Link the design to its decision. Mark unresolved decisions open.

## Threat Model

Keep this appendix heading visible between Files to Create or Modify and Technical Decisions.

Collapse the five template checkboxes under `Security checklist`.

Draw trust boundaries as dashed Architecture subgraphs.

```
subgraph trust_public["trust: public internet"]
subgraph trust_db["trust: service account"]
```

Tick applicable boxes. Give mitigations on the same line. Put unmitigated threats only in Open Questions.

Untrusted input includes injection, cross-site scripting (XSS), missing output encoding and unsafe deserialization. Permissions cover authentication and authorization.

The personal data check covers data handling when credentials or secrets leak. The credential or secret check covers exposure itself.

Check code, shell or SQL built from input for server-side request forgery (SSRF), remote code execution (RCE), unsafe eval and dynamic execution.

## Reliability checklist

For retries, migrations, queues, timeouts, idempotency or persisted schemas, cite each applicable check and source.

## Boundaries

- Put undocumented decisions in Open Questions, even after interview agreement. Never rely on them.

- Record missing modules, files or patterns as Open Questions. Never invent names or guess at unread code.

- Write in English regardless of spec language.

- Mark spec gaps `**QUESTION:**` under Open Questions. Leave deferred `**HOW:**` entries in the spec.
