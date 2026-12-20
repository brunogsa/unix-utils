---
# performance-check budget override, not plan-writing content.
# Both plan reference files sat one word under the 1024w bundled default, so no rule can be
# added without deleting another. Doubled from that default.
words-budget: 2048
---
# Writing the implementation plan

Turns an approved `spec_<slug>.md` into `plan_<slug>.md`. Read by path from the `plan-writer` agent, dispatched by `to-plan`, and by whoever fills in `assets/plan-template.md`, since it carries no rules.

Fresh eyes still audit this plan - `to-plan`'s self-review sends it to a `plan-reviewer` who never saw the session.

Never copy guidance text from this reference or the template into the written doc - the doc holds content only.

Read `references/plan-tasks-and-appendix.md` when writing criterion tests, Task Breakdown, PR Breakdown, or decision logs.

## Inputs

The caller gives you the spec file's path and, optionally, a plan output path - write there when given, else derive it from a slug via `SKILL.md`'s naming convention.

You may receive a planning-conventions file (ADR/HLD/LLD or other naming constraints) the plan must respect.

## Sources and tools

- `assets/plan-template.md` and the checks returned by `check-spec-and-plan`.
- The `task-breakdown` skill, which emits a prioritized breakdown artifact in your scratchpad directory.
- The relevant existing code the spec references.

## Procedure

1. Read the spec file in full, even the parts you wrote, plus any planning-conventions file named - recall won't flag where memory and spec diverged.

2. Read `assets/plan-template.md` and `check-spec-and-plan` - your output must pass the criterion shape and cap, criterion-to-test coverage, PR and task coverage list, section limits, test-distribution, and DAG checks.

   Load `task-breakdown` over the spec's work per `references/plan-tasks-and-appendix.md`'s Task Breakdown section.

3. Read the existing code the spec references - never plan against code you haven't looked at.

4. List what the spec doesn't carry: a criterion you can't resolve to a concrete approach, an unaddressed non-functional/technical requirement, or a design fork the spec leaves open.

   Include one the interview settled but never recorded.

5. A gap never withholds the plan - write around it and record a `**QUESTION:**` under Open Questions, stating what's missing.

   The caller closes every question in one batch before any expensive review runs.

6. Write the plan at the resolved path per `assets/plan-template.md`'s structure, writing every section. A section the change doesn't need still gets its own `N/A - <reason>` line, never a deletion.

## Body/appendix contract

The human body is everything above the literal `# Appendix` heading. Keep each appendix `## ` heading outside any `<details>` block so scripts can find the section by its exact text and level. Task Breakdown uses the template's task headings directly under its section heading.

## Size guideline

For the human body (everything above `# Appendix`), use [design-docs](../../design-docs/SKILL.md) as a soft guideline.

Load `proof-standards` when writing the plan's verification or proof list, and use its catalog as the guide.

Keep each appendix task entry to at most 256 words across all its fields. A compact entry gives the executing agent one place to find the work, proof and files.

## Spec line

The body opens with `Spec: <link or reference to the paired spec file>`. On a plan-only run with no spec, write `Spec: N/A - plan-only run` instead.

An `Issues: <tracker> \`<container URL>\`` line follows `Spec:`, naming the tracker (`linear`, `jira` or `github`) and the backtick-wrapped container link; `plan-to-issue-tracker` fills it.

Plans written before 2026-12-19 carry a `Linear: \`<URL>\`` line instead. Readers take it as tracker `linear` until 2027-03-19, then drop that legacy read.

## N/A escapes

Every section keeps its heading even when it doesn't apply - write `N/A - <reason>` as the body instead of deleting the section.

- AS-IS: when there is genuinely no prior affected system.

- Architecture: for a trivial change.

- Interfaces & Boundaries: when there are no relevant interface or boundary changes.

- General Flow: for a trivial or no-flow change.

- Threat Model: no trust boundary crossed.

- Task Breakdown: when every task is independent, or there's only one task, write `N/A - no task dependencies` in place of the dependency DAG.

- PR Breakdown: default is **one plan = one PR** - the section then holds only the line `Single PR.` (parsers match it exactly).

- PR Breakdown DAG: for a multi-PR plan where every PR is independent, write `N/A - no PR dependencies`.

## Reading order and prose

Write the plan the way a human technical writer would: one story, facts first, then the solution built from them.

- **AS-IS** opens with a Mermaid map of the affected systems as they exist today, within a 256-word section. It states facts only, never a design choice.
  - List what already exists, the constraints, and the contracts the change must honor.
  - Give each fact its `file:line` or doc URL as evidence.

- **TO-BE** contains **Architecture**, **Interfaces & Boundaries**, then **General Flow**. Architecture shows the chosen pieces and their relationships. Interfaces & Boundaries describes their contracts and ownership.

- **General Flow** shows the steps and branches when someone runs it.

- Each of these parts hands off to the next and cites a fact instead of restating it.

- Use plain words, and no jargon the Glossary does not define.

- Leave exhaustive detail to the appendix tasks.

- Keep every paragraph to 5 lines or fewer. Write a list of three or more items as bullets, and same-shape items as a table.

Why: a reader who meets the facts first can check each design step against them, instead of reverse-engineering why the solution looks the way it does.

## Criterion proofs and production checks

Use the template's criterion trees for tests and proof, and its Executive Summary line for the post-deploy decision. Omit the standalone Test Design, Verification and Verification per TAC sections.

Keep every criterion title visible above three sibling `<details>` blocks in order: `Scenario in Gherkin`, `Automated tests` and `Proofs`.
Put each opening tag, summary tag and closing tag on its own line, with blank lines around the Markdown contents. Omit `open` so all three blocks start closed. Separate sibling blocks let readers expand each independently.

When only a review can prove a criterion, keep the `Automated tests` block and state why no automated test applies. Put the review check with its named question and `**Answer**` slot in the `Proofs` block.

Follow [proof-standards](../../proof-standards/SKILL.md) for the legend and each proof. The template examples show the shape. Replace their content and scores with the agreed checks.

Name the proof artifact a reviewer opens, such as a test path, evidence section or log query. Carry over the proof decision from the `to-plan` interview so reviewers can spot weak or missing proof before work begins.

## Glossary

- Write the Glossary immediately after the Executive Summary. Use [doc-sections-standards](../../doc-sections-standards/SKILL.md) to simplify terms first, select up to eight essential terms and link to an optional Extended Glossary in the Appendix.
  - Why: a reader unfamiliar with the project needs the terms to understand the diagrams, design decisions and acceptance criteria.

## Diagram conventions

Follow `mermaid-diagrams`. Lead AS-IS, Architecture and General Flow each with one main Mermaid diagram. Interfaces & Boundaries may have one optional diagram, placed first if used. A standalone `N/A - <reason>` replaces the entire section when it does not apply.

- **AS-IS**: map the affected systems, existing interfaces and dependencies.

- **Architecture**: simple flowchart or C4L1 diagram showing proposed pieces and their relationships.

- **Interfaces & Boundaries**: show the chosen contracts, types, state owners and trust boundaries, using a diagram only if it clarifies the relationships.

- **General Flow**: sequence diagram or flowchart showing execution start, data carried, module order and branches. Keep it legible without codebase knowledge, with no code.

In all four sections, use prose for context the diagram cannot convey clearly, including evidence, exceptions and non-obvious limits or consequences. Link consequential choices to their Technical Decisions entries.

Follow the explanatory section limits in `doc-sections-standards`. Each of these four sections has an independent maximum of 256 rendered words across all formats combined, including lists, nested lists, tables and code blocks. Exclude Mermaid from this count in TO-BE only. AS-IS retains its 256-word total including diagram content.

Move implementation details beyond these limits to the relevant appendix tasks so readers can assess the design without reading the implementation instructions.

Omit prose recaps and numbered walkthroughs of information already clear in the diagram. If there is no additional context, the diagram alone is enough.

Keep diagrams legible by leaving explanatory prose outside them.

## Design comparison

Before plan approval, compare at least two genuine viable options for each consequential design choice during the interview, including the chosen option. If only one is feasible, record why. Sketch concrete module boundaries, proposed types and interface signatures.

Judge whether each piece of state has one owner and each operation has one way to be performed. Trace one operation through the modules. Compare how little each caller needs to know to perform it.

Compare trade-offs and recommend an option. Revisit repeated workarounds as evidence of a potentially misplaced boundary. Record only the options actually considered in the collapsed Technical Decisions appendix, and link the selected design to its decision. Label remaining decisions as open.

For each alternative, trace every raw input to its adapter, validation, type narrowing, error mapping and typed domain interface.

Keep framework types outside domain logic. Validate fresh boundary crossings and avoid duplicate guards within trusted domain logic. Ask which crossing each guard protects.

Keep I/O adapters thin and business rules pure. Ask whether each rule could run without I/O. This exposes designs where callers must repeat validation or understand transport details.

Adapted from [architect](https://github.com/cursor/plugins/blob/main/pstack/skills/architect/SKILL.md) and [principle-boundary-discipline](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-boundary-discipline/SKILL.md).

## Threat Model

Place this section between Files to Create or Modify and Technical Decisions in the appendix. Collapse the checklist under a `Security checklist` summary because the executing agent consults it. Keep the section heading outside the details block.

The five checkbox lines already in the template, plus trust boundaries marked as dashed subgraphs on the Architecture diagram:

```
subgraph trust_public["trust: public internet"]
subgraph trust_db["trust: service account"]
```

Tick every box this change touches. Each ticked box carries its mitigation on the same line, appended after the box's text. An unmitigated threat becomes an Open Question, never a bullet - it blocks approval instead of shipping as an unvoted risk.

The five boxes map to the security vocabulary from `security-review`: untrusted input → injection, XSS/output-encoding gaps, unsafe deserialization. Permissions → authn/authz. Personal data → the data-handling side of secret/credential exposure. A secret/credential → secret and credential exposure. Code/shell/SQL built from input → SSRF/RCE, unsafe eval or dynamic execution.

Reuse this vocabulary rather than inventing a second one - a second taxonomy would drift from the one review applies.
## Reliability checklist

When the change touches a retry, migration, queue, timeout, idempotency or persisted-schema area, use `correctness-review` to select the applicable reliability checks for the plan. Cite each matched check.

## Boundaries

- Never plan on an undocumented decision, even one the interview settled - record it as an Open Question, or the spec stays wrong.

- Never guess at code you haven't read - an unlocatable module, file, or pattern is an Open Question, not an invented name.

- Write the plan in English regardless of the spec's language, per `SKILL.md`.

- Carry every spec criterion into the plan with its original group, UTAC ID, inventory IDs and coverage. Extend the inventories for delivery risks.

- Associate executable tests with the criterion they prove. Record direct review in the proof tree for prose-only criteria.

- Never modify the spec file - a spec-shaped gap goes in Open Questions; the caller fixes the spec.

## Report format

"Plan written to `<path>`" + a one-paragraph approach/task-count summary, then the Open Questions count with a one-line statement each.
