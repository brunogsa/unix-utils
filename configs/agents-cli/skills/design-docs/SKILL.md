---
name: design-docs
description: "USE PROACTIVELY when authoring an ADR, HLD, LLD, RFC, design doc, tech design, experiment report, eval or spike write-up, spec_[slug].md, plan_[slug].md, or payload schema - routes to templates, rules, and worked examples."
user-invocable: false
---

# Design & Build Docs - ADR / HLD / LLD / spec / plan

Load the companion skills that apply to the document.

- **`doc-standards`** for prose, comments, and density checks.

- **`mermaid-diagrams`** for diagram validation, renderer versions, and parse traps.

Commit ADRs, HLDs and LLDs in `docs/`. Keep the spec and plan untracked and delete them after the PR.

Use ADRs, HLDs and LLDs to agree on decisions. Use those decisions to write the spec and plan for implementation.

Keep test strategy, task titles, and launch dependencies in durable docs. Put commit tasks, file paths, and test titles in the plan.

Use `brainstorm-why` and `brainstorm-how` to interview, and `to-spec`, `to-plan`, and `task-breakdown` to draft and review. Both drafting skills run [check-spec-and-plan](../check-spec-and-plan/SKILL.md).

For specs and plans, apply the [living document conventions](references/living-spec-and-plan.md) for filenames, discovery, worktree lifetime and updates during implementation.

## Who owns what (single source of truth)

Keep the full content with its owner.

| Concern | Owner | Others |
|---|---|---|
| Why / business context | HLD (epic) · the spec (feature) | recap + link |
| Decision + alternatives | ADR; or HLD/LLD decision section / spec·plan log (minor) | recap + link the ADR |
| Structure, contracts, data model, de/para | LLD | recap + link the LLD |
| Diagrams - big-picture (C4L1, architecture; high-level flow/sequence/state) | HLD | recap + link, don't redraw |
| Diagrams - detailed (code/component design, data-model & endpoint schemas, detailed flow/sequence/state, corner/failure) | LLD | recap + link, don't redraw |
| Success metrics, UAT, test & launch strategy - high-level | HLD / LLD | spec/plan recap + link |
| Task breakdown - titles only (estimates, parallelization, cross-team deps) | HLD / LLD | plan expands to commit-tasks |
| Concrete testable acceptance criteria | the spec | HLD/LLD keep the high-level version + link |
| Test titles, commit-sized tasks, file paths, commit sketch | the plan | - |

Choose the document by the diagram's level of detail. A flow, sequence or state diagram can show the system in an HLD or one component in an LLD.

## Relating docs: recap + link by file, let sections flex

Give related docs a **brief standalone recap** and link by **file path, URL, or named anchor**. Section and page numbers can change.

If an OpenAPI or AsyncAPI parameter or field introduces a domain concept, define it in 1-2 sentences in its `description` and link to the LLD.

Point only to **existing artifacts** such as committed docs, merged ADRs, threads, and incident tickets. The doc's own origin issue is the exception.

Adjust each section to what the related documents already explain.

- If an upstream document covers the context, requirements or a decision, summarize that section and link to it. This shortens an LLD that references an HLD.

- If no upstream document covers the topic, include the full section. An LLD without an HLD needs the full Context and Requirements.

Apply this rule to every related pair, including HLD↔ADR, HLD↔LLD, LLD↔LLD, LLD↔ADR, HLD↔spec, LLD↔plan and spec↔plan.

## Within a doc: sections reference only what the reader already read

References between documents can point anywhere. Within a document, assume readers read sections in order.

- **A section may reference only earlier sections.** A forward reference forces readers to skip ahead mid-sentence.

- **The appendix is the only exception.** Any section may reference it because readers consult it as needed.

- **Tokens count as references.** Cite `(OQ-17)` or `(R-11)` only after its registry section. Before that, state the fact inline without the token.
  - Items in the same registry section may cite each other's tokens because the section's roadmap introduces every item.

- **Order sections knowns-first so refs flow backward**: Context → Requirements → Premises → Decisions → Risks → Open Questions → core solution (design, mappings, flows) → Appendix.
  - Open questions can cite the facts that raised them. The solution can cite all preceding sections. The HLD and LLD templates follow this order.

- **If two items refer to each other**, summarize the later item in the earlier one without citing its token.
  - Cite the earlier item's token in the later item. This applies to a premise and its risk or an open question and its risk.

- To signal that details follow, write "detalhado adiante" or "detailed ahead" without a link, anchor, token or section number.

- Use this order for ADRs, HLDs, LLDs, specs and implementation plans. A plan's knowns are its AS-IS section, which precedes TO-BE.

## RFC is a status, not a doc

While the HLD or ADR circulates for comments, set its `Status` to RFC (`Draft → RFC / In Review → Accepted`).
Skip a separate RFC document because it would duplicate the design.

## Rules of thumb

- For estimates, parallel work and cross-team dependencies, keep durable documents at the level of task titles, test and launch strategy, and success metrics.

- Keep file paths, commit-sized tasks and concrete test titles only in the temporary plan. They guide implementation through the tasklist and go stale after the build.

- Keep code bodies in the repo. Document interfaces and schemas in the LLD and list file paths and tasks in the plan.

- Write an ADR for a decision you expect to debate again in 6-12 months.
  - Record a minor decision in one line in the spec or plan decision log. Write an ADR if it becomes significant.

- **Mark every named artifact as existing or new.** A flag, field, header, error code, or endpoint says whether it exists today or this design introduces it.
  - A changed behavior states today's behavior next to the new one.
  - The distinction between "reuse" and "build" affects the estimate and the review.

- **A durable doc describes the current design, not its own history or the project's status.**
  - Drop draft history ("a rule from an earlier draft"), transient status ("no plan exists yet"), and calendar trivia ("that date is a holiday").
  - These details go stale within days. Git records the draft history.

## Decisions, Premises, Risks, Open Questions - how to structure them

Number Decisions, Premises, Risks and Open Questions in HLDs and LLDs. Use `D-`, `PR-`, `R-` and `OQ-` as stable cross-reference anchors.
Give each item a heading and group items by theme before ordering them.

See [`references/dpro-structure.md`](./references/dpro-structure.md) for detailed rules on labeling, token ordering, burn-down lists, and roadmaps.

## The five docs at a glance

Use this table to choose a document.

| Doc | Lifespan | Job |
|---|---|---|
| **ADR** | Durable | Decide - one significant decision + alternatives |
| **HLD** | Durable | Design (system / epic) - what & why across alternatives |
| **LLD** | Durable | Design (one component) - structure, contracts, data, de/para |
| **Spec** | Throwaway | Why / What - requirements + acceptance criteria, one feature |
| **Plan** | Throwaway | Build - tasks, files, commits, test titles, one feature |
| **Experiment report** | Durable | Evidence - one question, one run |

A change is **significant** if it is hard to reverse or affects other teams.
For a contained change that is easy to reverse, write the spec and then the plan.
For a significant change, write the durable document first, then the spec and plan.

```mermaid
flowchart TD
  start(["Change to make"]):::start
  q1{"Significant?<br/>hard to reverse OR cross-team blast radius"}
  q2{"What are you capturing?"}

  adr["ADR - one decision + alternatives<br/>(standalone if significant, else a section)"]
  hld["HLD - system / epic design<br/>what & why across alternatives"]
  lld["LLD - one component<br/>structure, contracts, data, de/para, diagrams"]

  spec["Spec (throwaway)<br/>why / what + acceptance criteria"]
  plan["Plan (throwaway)<br/>tasks, files, commits, test titles"]
  build(["Build"])

  start --> q1
  q1 -->|"no"| spec
  q1 -->|"yes"| q2
  q2 -->|"a decision"| adr
  q2 -->|"a system / epic"| hld
  q2 -->|"one component"| lld
  hld -->|"per component"| lld
  adr --> spec
  lld --> spec
  spec --> plan
  plan --> build

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

## Templates and worked examples - start here to write one

Copy the matching `assets/` template and read its `references/` example. Follow [doc-sections-standards](../doc-sections-standards/SKILL.md) for page length and common sections.

The examples passed diagram validation with `mermaid-diagrams`. Load it before pasting your own diagrams.

- Start an HLD with the TODOs and authoring notes in `assets/template-hld.md`.
  - See `references/example-good-hld.md` for MoSCoW scope, numbered premises, decisions and risks, sequence and state diagrams, and an appendix.

- Start an ADR with the TODOs in `assets/template-adr.md`. See `references/example-good-adr.md` for a decision, alternatives with +/-/~ trade-offs and consequences.
  - State each fact once. Decision states the choice, Rationale explains why the costs are acceptable and Consequences lists the costs.

  - Say whether each alternative breaks existing behavior or adds to it. Identify discarded alternatives and explain why you rejected them.

- Use `assets/template-experiment-report.md` to report an eval, A/B comparison, spike or benchmark.

  - [Instruction] **CRITICAL: Never fabricate an experiment report's data or results.**
    - [Why] Invented evidence can make an untested decision look justified.

  - [Instruction] Write an experiment report only when real, verifiable run data supports its claims.
    - [Why] Readers need to trace each claim to an observation from the run.

  - [Instruction] Run the experiment to collect the required evidence when existing results cannot support the requested report.
    - [Why] A fresh measurement can answer a question that existing data leaves open.

  - [Instruction] If the required evidence cannot be obtained, withhold the experiment report and tell the requester what blocked measurement.
    - [Why] The requester needs to know why the evidence is missing to resolve the problem.

- Start an LLD with `assets/template-lld.md`. Describe one component's code design, data model, contracts, de/para mappings, error handling, concurrency and observability in enough detail to implement it.
  - See `references/example-good-lld.md` for numbered premises, decisions, risks and open questions with `PR-`/`D-`/`R-`/`OQ-` tokens.
    It focuses on de/para mappings, shows the call sequence in a diagram and includes source and destination schemas in the appendix.

  - The template's opening comment explains which details belong in the HLD and which belong in the LLD.

- Write the spec using the authoring contract in [spec-standards](../spec-standards/SKILL.md).

- Write the plan using the authoring contract in [plan-standards](../plan-standards/SKILL.md).
  - Never infer either template from the ownership and detail guidelines above. They omit the required document structure.

- Render request, response and event payloads as annotated JSONC. Copy `references/example-good-schema.jsonc`.
  - Use real values. Give each field its type, required status, constraints and an optional description.
  - See [`references/schema-jsonc-rules.md`](./references/schema-jsonc-rules.md) for line-length, description, and enum formatting rules.

- In de/para mappings, qualify every field by its system.
  - Prefix fields with their source or destination system (`pic.`, `sge.`, `hub.`, `crm.`) or `const` for a literal. The prefix distinguishes fields with the same name.

  - Throughout the document, name the system that owns each field, term and value.
    - When one output combines several records, name the source record for each value, as in "`quantity` 79 (Contrato Venda)".

  - Validate the mapping against a production payload before you finalize it. Vendor examples can miss edge cases.

  - If a field has no destination because the concept does not apply there, explain why. Never call this a gap.
