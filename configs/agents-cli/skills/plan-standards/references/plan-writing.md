---
# performance-check budget override, not plan-writing content.
# Both plan reference files sat one word under the 1024w bundled default, so no rule can be
# added without deleting another. Doubled from that default.
words-budget: 2048
---
# Writing the implementation plan

Use this reference to turn an approved `spec_<slug>.md` into `plan_<slug>.md`.
`to-plan` dispatches `plan-writer`, which reads this file by path. Anyone filling in `assets/plan-template.md` needs these rules because the template omits them.

During self-review, `to-plan` sends the plan to a `plan-reviewer` with no prior session context.

Keep guidance from this reference and the template out of the finished plan.

Read `references/plan-tasks-and-appendix.md` when writing criterion tests, Task Breakdown, PR Breakdown, or decision logs.

## Inputs

The caller supplies the spec path. Use the caller's plan output path if provided. Otherwise derive it from the slug using the naming convention in `SKILL.md`.

You may receive a planning-conventions file (ADR/HLD/LLD or other naming constraints) the plan must respect.

## Sources and tools

- `assets/plan-template.md` and the checks returned by `check-spec-and-plan`.
- The `task-breakdown` skill, which emits a prioritized breakdown artifact in your scratchpad directory.
- The relevant existing code the spec references.

## Procedure

1. Read the full spec, including parts you wrote, and any named planning-conventions file. What you remember may differ from the text.

2. Read `assets/plan-template.md` and `check-spec-and-plan`. Your plan must pass checks for criterion format and count, criterion-to-test coverage, PR and task coverage lists, section limits, test distribution and DAGs.

   Load `task-breakdown` over the spec's work per `references/plan-tasks-and-appendix.md`'s Task Breakdown section.

3. Read the existing code the spec references before planning changes to it.

4. List gaps in the spec, including criteria without a concrete approach, missing non-functional or technical requirements and unresolved design choices.

   Include decisions the interview settled but left undocumented.

5. Continue writing the plan even if you find a gap. Record what is missing under Open Questions with `**QUESTION:**`.

   The caller closes every question in one batch before any expensive review runs.

6. Write the plan at the resolved path using `assets/plan-template.md`. Keep every section. Write `N/A - <reason>` for any section the change does not need.

## Body/appendix contract

The main text ends at the literal `# Appendix` heading. Keep each appendix `## ` heading outside `<details>` blocks so scripts can match its exact text and level.
Put the template's task headings directly under Task Breakdown.

## Size guideline

Use [design-docs](../../design-docs/SKILL.md) as a guideline for the length of the main text above `# Appendix`.

Load `proof-standards` when writing the plan's verification or proof list, and use its catalog as the guide.

Keep each appendix task entry to at most 256 words across all its fields. A compact entry gives the executing agent one place to find the work, proof and files.

## Spec line

The body opens with `Spec: <link or reference to the paired spec file>`. On a plan-only run with no spec, write `Spec: N/A - plan-only run` instead.

An `Issues: <tracker> \`<container URL>\`` line follows `Spec:`, naming the tracker (`linear`, `jira` or `github`) and the backtick-wrapped container link; `plan-to-issue-tracker` fills it.

Plans written before 2026-12-19 carry a `Linear: \`<URL>\`` line instead. Readers take it as tracker `linear` until 2027-03-19, then drop that legacy read.

## N/A escapes

Keep every heading. For sections that do not apply, write `N/A - <reason>` as the body.

- AS-IS: when there is genuinely no prior affected system.

- Architecture: for a trivial change.

- Interfaces & Boundaries: when there are no relevant interface or boundary changes.

- General Flow: for a trivial or no-flow change.

- Threat Model: no trust boundary crossed.

- Task Breakdown: when every task is independent, or there's only one task, write `N/A - no task dependencies` in place of the dependency DAG.

- PR Breakdown defaults to one PR per plan. In that case write only `Single PR.` because parsers match it exactly.

- PR Breakdown DAG: for a multi-PR plan where every PR is independent, write `N/A - no PR dependencies`.

## Reading order and prose

State the facts first, then explain the solution they support.

- **AS-IS** opens with a Mermaid map of the affected systems as they exist today, within a 256-word section. It states facts only, never a design choice.
  - List what already exists, the constraints, and the contracts the change must honor.
  - Give each fact its `file:line` or doc URL as evidence.

- **TO-BE** contains **Architecture**, **Interfaces & Boundaries**, then **General Flow**. Architecture shows the chosen pieces and their relationships. Interfaces & Boundaries describes their contracts and ownership.

- **General Flow** shows the steps and branches when someone runs it.

- Connect each section to the next by citing earlier facts without repeating them.

- Use plain words, and no jargon the Glossary does not define.

- Leave exhaustive detail to the appendix tasks.

- Keep every paragraph to 5 lines or fewer. Write a list of three or more items as bullets, and same-shape items as a table.

When readers know the facts first, they can check each design choice against the constraints that justify it.

## Criterion proofs and production checks

Use the template's criterion trees for tests and proof, and its Executive Summary line for the post-deploy decision. Omit the standalone Test Design, Verification and Verification per TAC sections.

Keep every criterion title visible above three sibling `<details>` blocks in order: `Scenario in Gherkin`, `Automated tests` and `Proofs`.
Put each opening tag, summary tag and closing tag on its own line, with blank lines around the Markdown contents.
Omit `open` so each block starts closed and readers can expand it independently.

When only a review can prove a criterion, keep the `Automated tests` block and state why no automated test applies.
Put the review check with its named question and `**Answer**` slot in the `Proofs` block.

Follow [proof-standards](../../proof-standards/SKILL.md) for the legend and each proof. The template examples show the shape. Replace their content and scores with the agreed checks.

Name the artifact a reviewer opens, such as a test path, evidence section or log query.
Record the `to-plan` interview's proof decision so reviewers can spot weak or missing proof before work begins.

## Glossary

- Write the Glossary immediately after the Executive Summary. Use [doc-sections-standards](../../doc-sections-standards/SKILL.md) to simplify terms first, select up to eight essential terms and link to an optional Extended Glossary in the Appendix.
  - Why: a reader unfamiliar with the project needs the terms to understand the diagrams, design decisions and acceptance criteria.

## Diagram conventions

Follow `mermaid-diagrams`. Start AS-IS, Architecture and General Flow with one main Mermaid diagram each. Place the optional Interfaces & Boundaries diagram first if used.
Write only `N/A - <reason>` in any section that does not apply.

- **AS-IS**: map the affected systems, existing interfaces and dependencies.

- **Architecture**: simple flowchart or C4L1 diagram showing proposed pieces and their relationships.

- **Interfaces & Boundaries**: show the chosen contracts, types, state owners and trust boundaries, using a diagram only if it clarifies the relationships.

- **General Flow**: sequence diagram or flowchart showing execution start, data carried, module order and branches. Keep it legible without codebase knowledge, with no code.

In all four sections, use prose for context the diagram cannot convey clearly, including evidence, exceptions and non-obvious limits or consequences. Link consequential choices to their Technical Decisions entries.

Follow the explanatory section limits in `doc-sections-standards`. Count each section separately, with a maximum of 256 rendered words across all formats, including lists, nested lists, tables and code blocks.
Count Mermaid content in AS-IS. Exclude it only in TO-BE.

Move implementation details beyond these limits to the relevant appendix tasks so readers can assess the design without reading the implementation instructions.

Omit prose recaps and numbered walkthroughs of information already clear in the diagram. If there is no additional context, the diagram alone is enough.

Keep diagrams legible by leaving explanatory prose outside them.

## Design comparison

During the interview before approval, compare at least two viable options for each consequential design choice, including the chosen option.
If only one is feasible, record why. Sketch concrete module boundaries, proposed types and interface signatures.

Check that each piece of state has one owner and each operation has one implementation path. Trace an operation through the modules. Compare what each caller needs to know.

Compare trade-offs and recommend an option. Check whether repeated workarounds indicate a misplaced boundary.
Record only options actually considered in the collapsed Technical Decisions appendix. Link the selected design to its decision and mark unresolved decisions as open.

For each alternative, trace every raw input to its adapter, validation, type narrowing, error mapping and typed domain interface.

Keep framework types outside domain logic. Validate fresh boundary crossings and avoid duplicate guards within trusted domain logic. Ask which crossing each guard protects.

Keep I/O adapters thin and business rules pure. Ask whether each rule could run without I/O. This exposes designs where callers must repeat validation or understand transport details.

Adapted from [architect](https://github.com/cursor/plugins/blob/main/pstack/skills/architect/SKILL.md) and [principle-boundary-discipline](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-boundary-discipline/SKILL.md).

## Threat Model

Place this section between Files to Create or Modify and Technical Decisions in the appendix. Leave the heading visible.
Collapse the checklist under a `Security checklist` summary for the executing agent.

Use the template's five checkboxes. Mark trust boundaries as dashed subgraphs in the Architecture diagram.

```
subgraph trust_public["trust: public internet"]
subgraph trust_db["trust: service account"]
```

Tick every applicable box and append its mitigation on the same line. Put unmitigated threats in Open Questions, never in checklist bullets. They block approval.

Use the security terms from `security-review`. Untrusted input covers injection, XSS/output-encoding gaps and unsafe deserialization. Permissions cover authentication and authorization.
Personal data covers the data-handling aspects of secret and credential exposure. A secret/credential covers exposure of those values.
Code, shell or SQL built from input covers SSRF/RCE, unsafe eval or dynamic execution.

A second taxonomy could diverge from the terms reviewers use.
## Reliability checklist

When the change touches a retry, migration, queue, timeout, idempotency or persisted-schema area, use `correctness-review` to select the applicable reliability checks for the plan. Cite each matched check.

## Boundaries

- Record any undocumented decision as an Open Question, even if the interview settled it. Never base the plan on it.

- If you cannot locate a module, file or pattern, record an Open Question. Never invent a name or guess what unread code does.

- Write the plan in English regardless of the spec's language, per `SKILL.md`.

- Carry every spec criterion into the plan with its original group, UTAC ID, inventory IDs and coverage. Extend the inventories for delivery risks.

- Associate executable tests with the criterion they prove. Record direct review in the proof tree for prose-only criteria.

- Leave the spec file unchanged. Report gaps in Open Questions for the caller to fix.

## Report format

Start with "Plan written to `<path>`". Summarize the approach and task count in one paragraph. Give the Open Questions count and one line per question.
