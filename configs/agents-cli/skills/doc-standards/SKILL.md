---
name: doc-standards
description: Use before writing, editing or reviewing documents, including Markdown, design docs, ADRs, README files and agent instructions. Use for page limits, counting pages and citing sources.
user-invocable: false
instructions-budget: 15
---

# Documentation standards

For comments and docstrings, see [code-comment-standards](../code-comment-standards/SKILL.md). For logs and progress reports, see [logging-standards](../logging-standards/SKILL.md).

For a full ADR, HLD, LLD, spec, plan or JSONC payload schema, use [design-docs](../design-docs/SKILL.md). It covers document choice, templates, examples, ownership and level of detail.

Use [doc-sections-standards](../doc-sections-standards/SKILL.md) for the executive summary, glossary, appendix and section limits.

- [Instruction] Before handing over a document, edit the prose with [unslop](../unslop/SKILL.md), then run [check-doc-format](../check-doc-format/SKILL.md) on the final text.
  - [Why] Even a small rewrite can change line lengths, links or list formatting.

When the user asks for a plainer version of your last explanation, use [bro](../bro/SKILL.md).

## Sources and terminology

AI!: In the bullet bellow I think a document mentioning its own step number is fine, if that is an anchor too. Also, the anchors, when mentioned, should be a link if possible too, even in the same document. Update design-docs if necessary so they are consistent.

- [Instruction] Cite a file path, URL or named anchor. Avoid bare symbols and IDs readers must look up. Link anchors whenever possible. Cite local step numbers only as anchors.
  - [Why] A bare name makes readers search. A number can point to a different step after an edit.

  - [Example] Cite `handleRetry` in `src/net/retry.ts`. If the heading is "Step 2. Retry", use `[Step 2](#step-2-retry)` where that link resolves.

  - [Example] Link local decisions, premises, risks and questions by their stable IDs. Outside that document, describe the behavior instead of citing `D-2` or `UTAC-3`.

AI!: About the bullet below, untracked evidence might not even be openable by the author, since I might delete it (specially if a temporary file etc)

- [Instruction] Cite only sources the reader can open. Summarize untracked or temporary evidence in the document, including any tasks or terms defined only there.
  - [Why] A local file may never reach other readers. Once someone deletes it, even the author can lose the evidence.

  - [Example] Replace the untracked reference `// see proof_erp-empty-stage.md §9` with `// In staging, the ERP rejected a payload with only bonus items and no kits.`

  - [Example] Omit `// until the schoolErrors task reports it`. The ticket already tracks the deferred work.

AI!: I think the one below has a nuance too. In AI era, every human is basically "unfamiliar" to a repo, since we no longer deep dive into it as used to, so this is specially important.

- [Instruction] Expand unfamiliar abbreviations and project shorthand on first use, even for teammates. Show the actual values when an example uses a formatting function.
  - [Why] Even frequent contributors may be reading this part of the code for the first time.

  - [Example] Expand `SA` / `SAP` to `sales_agreement` / `sales_agreement_product`. Show `"12345678000195" + "12.345.678/0001-95"` in place of `digits + formatCnpj(digits)`.

- [Instruction] Use "engineers" or "on-call" for technical readers. Reserve "ops" for the non-engineering operations team.
  - [Why] Calling both teams "ops" can send a reader to the wrong team.

## Standalone documents

AI!: The phrase below seems like an instruction. And it seems it should mention unslop skill, maybe even the bro skill, for some cases.

AI!: The link below seems like It could be in the beginning of the document, together with the other links/references.

- [Instruction] Find and update related documentation as part of the same change.
  - [Why] Reviewers need current docs to assess the change. Updates left for "later" often never happen.

AI!: I think the instruction below could probably be removed, if markedown-standards-fixer subagent has a proper "trigger" and description, that mentions the pair above.

### Document length and sections

AI!: The link below should be in the start of the document. All links together at the start of *standards doc. Encode it on skill-standards (I guess) and ensure all *standards files has this fixed too.

AI!: I dont know, I feel that page length should live here. And maybe a general recommendation about using executive summary, glossary and appendix too, even though the details lives in this other skill.

Open with an executive summary. Define recurring terms in a glossary when readers need them. Put supporting detail in an appendix so readers can follow the main argument without it.

For paged documents, count rendered pages. For Markdown, count 500 words per page.

- [Instruction] **CRITICAL: Aim for one page of core content. Never exceed six pages of core content.**
  - [Why] The longer the main text, the harder it is to find the decision and its supporting evidence.

- [Instruction] Keep the entire document, including the appendix, within 16 pages.
  - [Why] Readers also need to find supporting details without searching a long appendix.

### Information hierarchy and progressive disclosure

- [Instruction] Start the document and each section with the conclusion and the context needed to understand it. Follow with the evidence.
  - [Why] Readers who skim the opening lines can still find the decision.

- [Instruction] Use headings to put the decisions and actions first. Link to supporting details where readers need them.
  - [Why] Readers can follow the main argument and choose how much detail to read.
  - [Example] Show the rollout risk and rollback condition in the plan. Link to the test logs in the appendix.

- [Instruction] **CRITICAL: Collapse only material readers consult for reference or already have. Never hide what they need to act or decide.**
  - [Why] Readers can miss a required step or decision if they have to expand a section to see it.

AI!: I feels we are missing information hierarchy and progressive disclosure here

AI!: brofy the bullet below.

### Operational guidance

- [Instruction] In runbooks and standard operating procedures, tell engineers what they can observe. Leave out code symbols, file paths and line numbers.
  - [Why] An engineer can still find the event after someone renames a function or moves a file.

  - [Example] Write "Search the logs for the school's CNPJ. Every school sync entry includes it."

- [Instruction] Omit lists of paths, callers, dependencies or functions that tools can generate on demand.
  - [Why] IDEs, grep and documentation tools can regenerate these lists after a move. A manual copy goes stale.
  - [Example] Omit `// Used by: src/foo.ts, src/bar.ts, tests/baz.test.ts`. Readers can find the callers with grep.
  - [Example] Replace `// the OMS and Protheus error classifiers match it` with `// Search for the error classifier regex before changing this message.`

- [Instruction] When a document or script header cites a sibling file for a rule, cite the file that defines the rule. Skip intermediate references.
  - [Why] If the citation is wrong, readers have to search for the rule and guess what it says if they cannot find it.

- [Instruction] Ask the user before dispatching `markdown-standards-fixer`. With their consent, always delegate citation checks and corrections to that agent.
  - [Why] The agent runs check-rule-citations.py and reads both files without loading every candidate into the main context.
