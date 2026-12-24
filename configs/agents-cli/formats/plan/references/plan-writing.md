# Writing the implementation plan

Keep every section of [the plan template](../assets/plan-template.md). Write `N/A - <reason>` for any section the change does not need. Omit template instructions from the finished plan.

See [the task and PR guide](plan-tasks-and-appendix.md) for criterion tests, Task Breakdown, PR Breakdown and decision logs.

## Body/appendix contract

The main text ends at the literal `# Appendix` heading. Keep each appendix `## ` heading outside `<details>` blocks so scripts can match its exact text and level.

Put the template's task headings directly under Task Breakdown.

## Size guideline

Keep each appendix task entry to at most 256 words across all its fields. A compact entry gives readers one place to find the work, proof and files.

## Spec line

On the `Spec:` line, name the paired spec by title. Include its necessary context in this plan. For a plan without a spec, write `Spec: N/A - plan-only run`.

An exported plan includes `Issues: <tracker> \`<container URL>\`` after `Spec:`. The line names the tracker (`linear`, `jira` or `github`) and wraps the container link in backticks.

Plans written before 2026-12-19 use `Linear: \`<URL>\``. Readers interpret it as tracker `linear` until 2027-03-19, then stop accepting the legacy format.

## N/A escapes

Keep every heading. For sections that do not apply, write `N/A - <reason>` as the body.

- AS-IS does not apply if the change affects no existing system.

- Architecture does not apply to trivial changes.

- Interfaces & Boundaries does not apply if the change affects no relevant interface or boundary.

- General Flow does not apply to trivial changes or changes with no flow.

- Threat Model does not apply if the change crosses no trust boundary.

- In Task Breakdown, replace the dependency DAG with `N/A - no task dependencies` when all tasks are independent or there is only one task.

- PR Breakdown defaults to one PR per plan. In that case write only `Single PR.` because parsers match it exactly.

- For multi-PR plans, follow the [PR dependency diagram rules](../FORMAT.md#pr-dependency-diagram), including for independent PRs.

## Reading order and prose

State the facts first, then explain the solution they support.

- **AS-IS** opens with a Mermaid map of the affected systems as they exist today, within a 256-word section. It states facts only, never a design choice.
  - List what already exists, the constraints, and the contracts the change must honor.
  - Support each fact with a [verified source or appendix entry](../../document-sources.md).

- **TO-BE** contains **Architecture**, **Interfaces & Boundaries**, then **General Flow**. Architecture shows the chosen pieces and their relationships. Interfaces & Boundaries describes their contracts and ownership.

- **General Flow** shows the steps and branches when someone runs it.

- Connect each section to the next by citing earlier facts without repeating them.

- Use plain words, and no jargon the Glossary does not define.

- Leave exhaustive detail to the appendix tasks.

- Limit each paragraph to five lines. Use bullets for lists of three or more items and tables for items with the same structure.

When readers know the facts first, they can check each design choice against the constraints that justify it.

## Testable acceptance criteria

Record production checks in the Executive Summary. Omit standalone Test Design, Verification and Verification per TAC sections.

Follow the [TAC format](../../tac.md). Preserve every spec UTAC's ID, group, inventory IDs, coverage, verbatim title and scenario. Give DTACs their own inventories.

Derive DTACs from every approved source decision before drafting tasks. Name each affected skill, artifact or behavior, intended change, preserved behavior and verification. Group decisions only when their observable behavior and verification are identical.

Account for every decision by its disposition (adopted, modified, removed, declined, deferred or already covered). Record why any decision needs no delivery work. Trace decisions to criteria, criteria to tasks, and tasks to PRs in both directions. Include source context and links under the [source rules](../../document-sources.md).

Record agreed checks under each criterion. Put executable cases in `Automated tests`. For review-only criteria, explain why there and put the review check in `Proofs`.

## Glossary

- Put the Glossary after the Executive Summary. Simplify wording, select up to eight terms and link to an optional Extended Glossary in the Appendix.
  - Readers unfamiliar with the project need these terms to interpret the diagrams, design decisions and acceptance criteria.

## Explanatory sections

Apply the prose limit separately to Executive Summary, AS-IS, Architecture, Interfaces & Boundaries, and General Flow.

Keep each section to four short paragraphs or fewer. Limit each paragraph to four sentences.

Exclude diagrams, tables, code blocks, lists and link definitions from the prose count. In the Executive Summary only, also exclude the `Prod check after deploy` line. Move extra detail to the appendix.

## Diagram conventions

Give custom markers a visible legend. Start AS-IS, Architecture and General Flow with one main Mermaid diagram each. Place the optional Interfaces & Boundaries diagram first if used.

Write only `N/A - <reason>` in any section that does not apply.

- **AS-IS** maps affected systems, existing interfaces and dependencies.

- **Architecture** uses a simple flowchart or C4 level 1 (C4L1) diagram to show proposed components and their relationships.

- **Interfaces & Boundaries** shows the chosen contracts and types, who owns each piece of state and where trust boundaries lie. Use a diagram only if it clarifies the relationships.

- **General Flow** uses a sequence diagram or flowchart to show where execution starts, what data moves, which modules run in what order and where execution branches. Omit code.

  Readers should understand the flow without knowing the codebase.

In all four sections, use prose for context the diagram cannot convey clearly, including evidence, exceptions and non-obvious limits or consequences. Link consequential choices to their Technical Decisions entries.

Keep each of the four design sections within 256 rendered words. Count all formats, including lists, nested lists, tables and code blocks.

Count Mermaid content in AS-IS. Exclude it only in TO-BE.

Move implementation details that exceed these limits to the relevant appendix tasks. Readers can then assess the design without reading implementation instructions.

Omit prose recaps and numbered walkthroughs of information already clear in the diagram. If there is no additional context, the diagram alone is enough.

Keep diagrams legible by leaving explanatory prose outside them.

## Design comparison

For each consequential design choice, the collapsed Technical Decisions appendix compares at least two viable options, including the chosen one. If only one is feasible, explain why.

Include only options actually considered. Show module boundaries, types and interface signatures. Identify who owns each piece of state and where raw input becomes trusted domain data.

Link the selected design to its decision. Mark unresolved decisions as open.

## Threat Model

Place this section between Files to Create or Modify and Technical Decisions in the appendix. Leave the heading visible.

Collapse the checklist under a `Security checklist` summary.

Use the template's five checkboxes. Mark trust boundaries as dashed subgraphs in the Architecture diagram.

```
subgraph trust_public["trust: public internet"]
subgraph trust_db["trust: service account"]
```

Tick every applicable box and state on the same line how to reduce the risk. List threats without mitigations only in Open Questions, never in checklist bullets.

Untrusted input covers injection, cross-site scripting (XSS), missing output encoding and unsafe deserialization. Permissions cover authentication and authorization.

Use the personal data check for how the system handles data when secrets or credentials are exposed. Use the secret or credential check for exposure of the values themselves.

The check for code, shell or SQL built from input covers server-side request forgery (SSRF), remote code execution (RCE), unsafe eval or dynamic execution.

## Reliability checklist

When a change affects retries, migrations, queues, timeouts, idempotency or persisted schemas, cite each applicable check and its source.

## Boundaries

- Record any undocumented decision as an Open Question, even if the interview settled it. Never base the plan on it.

- If you cannot locate a module, file or pattern, record an Open Question. Never invent a name or guess what unread code does.

- Write the plan in English regardless of the spec's language.

- Each gap in the spec goes under Open Questions with a `**QUESTION:**` marker. Deferred `**HOW:**` entries stay in the spec.
