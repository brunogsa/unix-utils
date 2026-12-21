---
# performance-check budget override, not plan-writing content.
# Both plan reference files sat one word under the 1024w bundled default, so no rule can be
# added without deleting another. Doubled from that default.
words-budget: 2048
---
# Writing the implementation plan

Use this reference to turn an approved `spec_<slug>.md` into `plan_<slug>.md`.

`to-plan` starts `plan-writer` and points it to this file. Anyone filling in `assets/plan-template.md` needs these rules because the template omits them.

During self-review, `to-plan` sends the plan to a `plan-reviewer` with no prior session context.

Keep guidance from this reference and the template out of the finished plan.

Read `references/plan-tasks-and-appendix.md` when writing criterion tests, Task Breakdown, PR Breakdown, or decision logs.

## Inputs

The caller supplies the spec path. Use the caller's plan output path if provided. Otherwise derive it from the slug using the naming convention in `SKILL.md`.

Follow any planning conventions the caller supplies, including ADR, HLD, LLD or other naming constraints.

## Sources and tools

- `assets/plan-template.md` and the checks returned by `check-spec-and-plan`.
- The `task-breakdown` skill writes a prioritized breakdown to the scratchpad directory.
- The relevant existing code the spec references.

## Procedure

1. Read the full spec, including parts you wrote, and any named planning-conventions file. What you remember may differ from the text.

2. Read `assets/plan-template.md` and `check-spec-and-plan`. The plan must pass checks for criterion format and count, PR and task coverage lists, section limits, test distribution and dependency graphs.

   It must also pass the check that matches criteria to tests.

   Use `task-breakdown` for the work in the spec. Follow the Task Breakdown section of `references/plan-tasks-and-appendix.md`.

3. Read the existing code the spec references before planning changes to it.

4. List gaps in the spec, including criteria without a concrete approach, missing non-functional or technical requirements and unresolved design choices.

   Include decisions the interview settled but left undocumented.

5. Continue writing the plan even if you find a gap. Record what is missing under Open Questions with `**QUESTION:**`.

   The caller resolves all questions together before starting any expensive review.

6. Write the plan at the resolved path using `assets/plan-template.md`. Keep every section. Write `N/A - <reason>` for any section the change does not need.

## Body/appendix contract

The main text ends at the literal `# Appendix` heading. Keep each appendix `## ` heading outside `<details>` blocks so scripts can match its exact text and level.

Put the template's task headings directly under Task Breakdown.

## Size guideline

Follow the [design-docs](../../design-docs/SKILL.md) length guidelines for the main text above `# Appendix`.

Load `proof-standards` and follow its catalog when writing the plan's verification or proof list.

Keep each appendix task entry to at most 256 words across all its fields. A compact entry gives the executing agent one place to find the work, proof and files.

## Spec line

The body opens with `Spec: <link or reference to the paired spec file>`. On a plan-only run with no spec, write `Spec: N/A - plan-only run` instead.

`plan-to-issue-tracker` adds `Issues: <tracker> \`<container URL>\`` after `Spec:`. The line names the tracker (`linear`, `jira` or `github`) and wraps the container link in backticks.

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

- In a multi-PR plan with independent PRs, replace the PR Breakdown DAG with `N/A - no PR dependencies`.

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

- Limit each paragraph to five lines. Use bullets for lists of three or more items and tables for items with the same structure.

When readers know the facts first, they can check each design choice against the constraints that justify it.

## Criterion proofs and production checks

Use the template's criterion blocks for tests and proof. Record whether to check production after deployment in the Executive Summary. Omit the standalone Test Design, Verification and Verification per TAC sections.

Follow [testable-acceptance-criteria](../../testable-acceptance-criteria/SKILL.md) for groups, titles, scenarios and proof entries. Keep copied UTACs in their original groups. Copy titles and scenarios verbatim.

Give each criterion an `Automated tests` block between `Scenario in Gherkin` and `Proofs`. For review-only criteria, explain why no automated test applies and put the review check in `Proofs`.

Record the checks agreed in the `to-plan` interview so reviewers can spot missing evidence before work begins.

## Glossary

- Write the Glossary immediately after the Executive Summary. Follow [doc-sections-standards](../../doc-sections-standards/SKILL.md) to simplify terms first, select up to eight essential terms and link to an optional Extended Glossary in the Appendix.
  - Readers unfamiliar with the project need these terms to interpret the diagrams, design decisions and acceptance criteria.

## Explanatory sections

Apply the prose limit separately to Executive Summary, AS-IS, Architecture, Interfaces & Boundaries, and General Flow.

Keep each section to four short paragraphs or fewer. Limit each paragraph to four sentences.

Exclude diagrams, tables, code blocks, lists and link definitions from the prose count. In the Executive Summary only, also exclude the `Prod check after deploy` line. Move extra detail to the appendix.

## Diagram conventions

Follow `mermaid-diagrams`. Give custom markers a visible legend. Start AS-IS, Architecture and General Flow with one main Mermaid diagram each. Place the optional Interfaces & Boundaries diagram first if used.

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

During the interview before approval, compare at least two viable options for each consequential design choice, including the chosen option.

If only one is feasible, record why. Sketch concrete module boundaries, proposed types and interface signatures.

Check that each piece of state has one owner and each operation has one implementation path. Trace an operation through the modules. Compare what each caller needs to know.

Compare the trade-offs and recommend an option. If the same workaround keeps coming up, check whether the modules divide responsibilities in the wrong place.

Record only options actually considered in the collapsed Technical Decisions appendix. Link the selected design to its decision and mark unresolved decisions as open.

For each alternative, trace every raw input from its adapter to the typed domain interface. Show where the code validates the input, narrows its type and translates errors.

Keep framework types outside domain logic. Validate data whenever it crosses a new boundary. Avoid repeating checks inside trusted domain logic. Ask which boundary each check protects.

Keep I/O adapters small and business rules pure. Ask whether each rule can run without I/O. This reveals when callers must repeat validation or understand how data travels.

Adapted from [architect](https://github.com/cursor/plugins/blob/main/pstack/skills/architect/SKILL.md) and [principle-boundary-discipline](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-boundary-discipline/SKILL.md).

## Threat Model

Place this section between Files to Create or Modify and Technical Decisions in the appendix. Leave the heading visible.

Collapse the checklist under a `Security checklist` summary for the executing agent.

Use the template's five checkboxes. Mark trust boundaries as dashed subgraphs in the Architecture diagram.

```
subgraph trust_public["trust: public internet"]
subgraph trust_db["trust: service account"]
```

Tick every applicable box and state on the same line how to reduce the risk. Threats without mitigations block approval. List them only in Open Questions, never in checklist bullets.

Use the security terms from `security-review`. Untrusted input covers injection, cross-site scripting (XSS), missing output encoding and unsafe deserialization. Permissions cover authentication and authorization.

Use the personal data check for how the system handles data when secrets or credentials are exposed. Use the secret or credential check for exposure of the values themselves.

The check for code, shell or SQL built from input covers server-side request forgery (SSRF), remote code execution (RCE), unsafe eval or dynamic execution.

A second set of categories could drift from the terms reviewers use.

## Reliability checklist

When a change affects retries, migrations, queues, timeouts, idempotency or persisted schemas, use `correctness-review` to select the plan's reliability checks. Cite each applicable check.

## Boundaries

- Record any undocumented decision as an Open Question, even if the interview settled it. Never base the plan on it.

- If you cannot locate a module, file or pattern, record an Open Question. Never invent a name or guess what unread code does.

- Write the plan in English regardless of the spec's language, per `SKILL.md`.

- Carry every spec criterion into the plan with its original group, UTAC ID, inventory IDs and coverage. Extend the inventories for delivery risks.

- Associate executable tests with the criterion they prove. Record direct review in the proof tree for prose-only criteria.

- Leave the spec file unchanged. Report gaps in Open Questions for the caller to fix.

## Report format

Start with "Plan written to `<path>`". Summarize the approach and task count in one paragraph. Give the Open Questions count and one line per question.
